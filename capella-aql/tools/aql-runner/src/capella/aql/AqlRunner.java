package capella.aql;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;
import java.util.stream.Stream;

import org.eclipse.acceleo.query.runtime.EvaluationResult;
import org.eclipse.acceleo.query.runtime.IQueryBuilderEngine.AstResult;
import org.eclipse.acceleo.query.runtime.IQueryEnvironment;
import org.eclipse.acceleo.query.runtime.IValidationMessage;
import org.eclipse.acceleo.query.runtime.IValidationResult;
import org.eclipse.acceleo.query.runtime.Query;
import org.eclipse.acceleo.query.runtime.impl.QueryBuilderEngine;
import org.eclipse.acceleo.query.runtime.impl.QueryEvaluationEngine;
import org.eclipse.acceleo.query.parser.AstValidator;
import org.eclipse.emf.ecore.util.ECrossReferenceAdapter;
import org.eclipse.acceleo.query.validation.type.EClassifierType;
import org.eclipse.acceleo.query.validation.type.IType;
import org.eclipse.emf.common.util.Diagnostic;
import org.eclipse.emf.common.util.Enumerator;
import org.eclipse.emf.common.util.URI;
import org.eclipse.emf.ecore.EObject;
import org.eclipse.emf.ecore.EPackage;
import org.eclipse.emf.ecore.EStructuralFeature;
import org.eclipse.emf.ecore.resource.Resource;
import org.eclipse.emf.ecore.resource.ResourceSet;
import org.eclipse.emf.ecore.resource.impl.ResourceSetImpl;
import org.eclipse.emf.ecore.xmi.XMLResource;
import org.eclipse.emf.ecore.xmi.impl.XMIResourceFactoryImpl;

/**
 * Evaluates AQL expressions on a Capella model outside Capella, with the AQL engine Capella
 * ships (AQL 7.0.0) and the Capella metamodel loaded dynamically from its Ecore files.
 * <p>
 * Differences from Capella: derived features are computed from their metamodel definition
 * (see {@link DerivedFeatures}); Capella / Sirius Java services are not available;
 * {@code allInstances()} returns empty, as in the Capella Interpreter.
 * <p>
 * Usage: {@code AqlRunner --ecores DIR --model FILE [--self-id ID] [--stats] EXPR... | -f FILE}
 * Output: one JSON object per expression, one per line.
 */
public final class AqlRunner {

	private AqlRunner() {
	}

	public static void main(String[] args) throws IOException {
		// UTF-8 output whatever the platform charset (the Python wrapper decodes UTF-8)
		System.setOut(new java.io.PrintStream(new java.io.FileOutputStream(java.io.FileDescriptor.out), true,
				"UTF-8"));
		System.setErr(new java.io.PrintStream(new java.io.FileOutputStream(java.io.FileDescriptor.err), true,
				"UTF-8"));
		Path ecores = null;
		Path model = null;
		String selfId = null;
		boolean stats = false;
		boolean checkOpposites = false;
		List<String> expressions = new ArrayList<>();
		for (int i = 0; i < args.length; i++) {
			switch (args[i]) {
				case "--ecores":
					ecores = Paths.get(args[++i]);
					break;
				case "--model":
					model = Paths.get(args[++i]);
					break;
				case "--self-id":
					selfId = args[++i];
					break;
				case "--stats":
					stats = true;
					break;
				case "--check-opposites":
					checkOpposites = true;
					break;
				case "-f":
					for (String line : Files.readAllLines(Paths.get(args[++i]), StandardCharsets.UTF_8)) {
						if (!line.isBlank() && !line.trim().startsWith("#")) {
							expressions.add(line.trim());
						}
					}
					break;
				default:
					expressions.add(args[i]);
			}
		}
		if (ecores == null || model == null) {
			System.err.println("usage: AqlRunner --ecores DIR --model FILE [--self-id ID] [--stats] EXPR... | -f FILE");
			System.exit(2);
		}

		ResourceSet rs = new ResourceSetImpl();
		rs.getResourceFactoryRegistry().getExtensionToFactoryMap().put("*", new XMIResourceFactoryImpl());
		// platform:/plugin/<plugin>/... -> <ecores>/<plugin>/...
		rs.getURIConverter().getURIMap().put(URI.createURI("platform:/plugin/"),
				URI.createFileURI(ecores.toAbsolutePath().toString() + File.separator));

		List<EPackage> packages = new ArrayList<>();
		List<Path> ecoreFiles;
		try (Stream<Path> walk = Files.walk(ecores)) {
			ecoreFiles = walk.filter(p -> p.toString().endsWith(".ecore")).sorted().collect(Collectors.toList());
		}
		for (Path p : ecoreFiles) {
			Resource r = rs.getResource(URI.createFileURI(p.toAbsolutePath().toString()), true);
			for (EObject root : r.getContents()) {
				if (root instanceof EPackage) {
					collect((EPackage) root, packages);
				}
			}
		}
		for (EPackage p : packages) {
			rs.getPackageRegistry().put(p.getNsURI(), p);
		}
		DerivedFeatures.install(packages);
		Operations.install(packages);

		Map<Object, Object> options = new HashMap<>();
		options.put(XMLResource.OPTION_RECORD_UNKNOWN_FEATURE, Boolean.TRUE);
		Resource modelResource = rs.createResource(URI.createFileURI(model.toAbsolutePath().toString()));
		modelResource.load(options);

		List<EObject> all = new ArrayList<>();
		for (Iterator<EObject> it = modelResource.getAllContents(); it.hasNext();) {
			all.add(it.next());
		}
		DerivedFeatures.ModelIndex index = new DerivedFeatures.ModelIndex(all);
		DerivedFeatures.setIndex(index);

		if (modelResource.getContents().isEmpty()) {
			System.err.println("The model file holds no element: " + model);
			System.exit(2);
		}
		EObject self = defaultSelf(modelResource);
		if (selfId != null) {
			self = modelResource.getEObject(selfId);
			if (self == null) {
				System.err.println("No element with id " + selfId);
				System.exit(2);
			}
		}

		// eInverse(): EMF's ECrossReferenceAdapter, which Capella's cross-referencer extends
		// (CapellaECrossReferenceAdapter -> SiriusCrossReferenceAdapter): it also returns the container
		// and references through features that have an opposite, derived ones included.
		ECrossReferenceAdapter crossReferencer = new ECrossReferenceAdapter();
		modelResource.eAdapters().add(crossReferencer);
		IQueryEnvironment env = Query.newEnvironmentWithDefaultServices(crossReferencer::getInverseReferences,
				Collections::emptySet);
		for (EPackage p : packages) {
			env.registerEPackage(p);
		}

		if (stats) {
			Map<String, Object> s = new LinkedHashMap<>();
			s.put("ecoreFiles", ecoreFiles.size());
			s.put("packages", packages.size());
			s.put("modelElements", all.size());
			s.put("self", render(self));
			s.put("derivedFeatureDefinitions", DerivedFeatures.definitionStats());
			s.put("unsupportedDerivedFeatures", DerivedFeatures.unsupportedDefinitions());
			System.out.println(Json.write(s));
		}

		if (checkOpposites) {
			System.out.println(Json.write(checkOpposites(all)));
		}

		QueryBuilderEngine builder = new QueryBuilderEngine(env);
		QueryEvaluationEngine engine = new QueryEvaluationEngine(env);
		AstValidator validator = new AstValidator(env);
		for (String expression : expressions) {
			System.out.println(Json.write(evaluate(expression, self, env, builder, engine, validator)));
		}
	}

	/**
	 * Self-test: for every reference with an eOpposite where at least one side is derived, check
	 * that v in o.f implies o in v.opposite, on every element of the model.
	 */
	private static Map<String, Object> checkOpposites(List<EObject> all) {
		Map<String, Integer> checked = new java.util.TreeMap<>();
		Map<String, List<String>> mismatches = new java.util.TreeMap<>();
		for (EObject o : all) {
			for (org.eclipse.emf.ecore.EReference r : o.eClass().getEAllReferences()) {
				org.eclipse.emf.ecore.EReference opp = r.getEOpposite();
				if (opp == null || !(r.isDerived() || opp.isDerived())) {
					continue;
				}
				String key = DerivedFeatures.qualifiedName(r) + " <-> " + opp.getName();
				Object v = o.eGet(r);
				Collection<?> values = v instanceof Collection ? (Collection<?>) v
						: v == null ? Collections.emptyList() : Collections.singletonList(v);
				for (Object t : values) {
					checked.merge(key, 1, Integer::sum);
					Object back = ((EObject) t).eGet(opp);
					boolean ok = back instanceof Collection ? ((Collection<?>) back).contains(o) : back == o;
					if (!ok) {
						List<String> l = mismatches.computeIfAbsent(key, k -> new ArrayList<>());
						if (l.size() < 3) {
							l.add(render(o) + " -> " + render(t));
						}
					}
				}
			}
		}
		Map<String, Object> out = new LinkedHashMap<>();
		out.put("oppositePairsWithValues", checked.size());
		out.put("valuesChecked", checked.values().stream().mapToInt(Integer::intValue).sum());
		out.put("mismatchingPairs", mismatches.size());
		out.put("mismatches", mismatches);
		return out;
	}

	private static EObject defaultSelf(Resource r) {
		EObject root = r.getContents().get(0);
		EStructuralFeature roots = root.eClass().getEStructuralFeature("ownedModelRoots");
		if (roots != null) {
			List<?> l = (List<?>) root.eGet(roots);
			if (!l.isEmpty()) {
				return (EObject) l.get(0); // the SystemEngineering element
			}
		}
		return root;
	}

	private static void collect(EPackage p, List<EPackage> out) {
		out.add(p);
		for (EPackage sub : p.getESubpackages()) {
			collect(sub, out);
		}
	}

	static Map<String, Object> evaluate(String raw, EObject self, IQueryEnvironment env, QueryBuilderEngine builder,
			QueryEvaluationEngine engine, AstValidator validator) {
		Map<String, Object> out = new LinkedHashMap<>();
		out.put("expression", raw);
		String expression = raw.startsWith("aql:") ? raw.substring(4) : raw;
		DerivedFeatures.unsupportedUsed.clear();
		try {
			AstResult ast = builder.build(expression);
			List<String> syntax = new ArrayList<>();
			if (ast.getDiagnostic().getSeverity() != Diagnostic.OK) {
				for (Diagnostic d : ast.getDiagnostic().getChildren()) {
					syntax.add(d.getMessage());
				}
				if (syntax.isEmpty()) {
					syntax.add(ast.getDiagnostic().getMessage());
				}
				out.put("syntaxErrors", dedupe(syntax));
			}
			Map<String, Set<IType>> types = new HashMap<>();
			Set<IType> selfTypes = new LinkedHashSet<>();
			selfTypes.add(new EClassifierType(env, self.eClass()));
			types.put("self", selfTypes);
			IValidationResult vr = validator.validate(types, ast);
			List<String> messages = new ArrayList<>();
			for (IValidationMessage m : vr.getMessages()) {
				messages.add(m.getLevel() + ": " + m.getMessage());
			}
			if (!messages.isEmpty()) {
				out.put("validation", dedupe(messages));
			}
			Map<String, Object> vars = new HashMap<>();
			vars.put("self", self);
			EvaluationResult result = engine.eval(ast, vars);
			Object value = result.getResult();
			out.put("result", render(value));
			if (value instanceof Collection) {
				out.put("size", ((Collection<?>) value).size());
			}
			out.put("type", value == null ? "null" : typeName(value));
			if (result.getDiagnostic() != null && result.getDiagnostic().getSeverity() != Diagnostic.OK) {
				List<String> diags = new ArrayList<>();
				for (Diagnostic d : result.getDiagnostic().getChildren()) {
					diags.add(d.getMessage());
				}
				out.put("evaluationDiagnostics", dedupe(diags));
			}
		} catch (RuntimeException e) {
			out.put("error", e.getClass().getSimpleName() + ": " + e.getMessage());
		}
		if (!DerivedFeatures.unsupportedUsed.isEmpty()) {
			out.put("unsupportedDerivedFeatures", new ArrayList<>(DerivedFeatures.unsupportedUsed));
		}
		return out;
	}

	/** Removes repeated messages (one per collection element), keeping the count. */
	static List<String> dedupe(List<String> messages) {
		Map<String, Integer> counts = new LinkedHashMap<>();
		for (String m : messages) {
			counts.merge(m, 1, Integer::sum);
		}
		List<String> out = new ArrayList<>();
		for (Map.Entry<String, Integer> e : counts.entrySet()) {
			out.add(e.getValue() > 1 ? e.getKey() + " (x" + e.getValue() + ")" : e.getKey());
		}
		return out;
	}

	static String typeName(Object v) {
		if (v instanceof EObject) {
			EObject o = (EObject) v;
			return o.eClass().getEPackage().getName() + "::" + o.eClass().getName();
		}
		if (v instanceof List) {
			return "Sequence";
		}
		if (v instanceof Set) {
			return "OrderedSet";
		}
		return v.getClass().getSimpleName();
	}

	static Object render(Object v) {
		if (v == null || v instanceof String || v instanceof Number || v instanceof Boolean) {
			return v;
		}
		if (v instanceof Collection) {
			List<Object> l = new ArrayList<>();
			for (Object o : (Collection<?>) v) {
				l.add(render(o));
			}
			return l;
		}
		if (v instanceof Enumerator) {
			return ((Enumerator) v).getName();
		}
		if (v instanceof EObject) {
			EObject o = (EObject) v;
			EStructuralFeature name = o.eClass().getEStructuralFeature("name");
			Object n = name == null ? null : o.eGet(name);
			String t = typeName(o);
			return n == null || n.toString().isEmpty() ? "<" + t + ">" : n + " <" + t + ">";
		}
		return String.valueOf(v);
	}

	/** Minimal JSON writer (no dependency). */
	static final class Json {
		static String write(Object v) {
			StringBuilder b = new StringBuilder();
			write(v, b);
			return b.toString();
		}

		private static void write(Object v, StringBuilder b) {
			if (v == null) {
				b.append("null");
			} else if ((v instanceof Double && !Double.isFinite((Double) v))
					|| (v instanceof Float && !Float.isFinite((Float) v))) {
				write(v.toString(), b); // NaN / Infinity are not valid JSON numbers
			} else if (v instanceof Number || v instanceof Boolean) {
				b.append(v);
			} else if (v instanceof Map) {
				b.append('{');
				boolean first = true;
				for (Map.Entry<?, ?> e : ((Map<?, ?>) v).entrySet()) {
					if (!first) {
						b.append(", ");
					}
					first = false;
					write(String.valueOf(e.getKey()), b);
					b.append(": ");
					write(e.getValue(), b);
				}
				b.append('}');
			} else if (v instanceof Collection) {
				b.append('[');
				boolean first = true;
				for (Object o : (Collection<?>) v) {
					if (!first) {
						b.append(", ");
					}
					first = false;
					write(o, b);
				}
				b.append(']');
			} else {
				String s = v.toString();
				b.append('"');
				for (char c : s.toCharArray()) {
					switch (c) {
						case '"':
							b.append("\\\"");
							break;
						case '\\':
							b.append("\\\\");
							break;
						case '\n':
							b.append("\\n");
							break;
						case '\r':
							b.append("\\r");
							break;
						case '\t':
							b.append("\\t");
							break;
						default:
							if (c < 0x20) {
								b.append(String.format("\\u%04x", (int) c));
							} else {
								b.append(c);
							}
					}
				}
				b.append('"');
			}
		}
	}
}
