package capella.aql;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.Deque;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import org.eclipse.emf.common.util.Enumerator;
import org.eclipse.emf.ecore.EAnnotation;
import org.eclipse.emf.ecore.EClass;
import org.eclipse.emf.ecore.EClassifier;
import org.eclipse.emf.ecore.EObject;
import org.eclipse.emf.ecore.EPackage;
import org.eclipse.emf.ecore.EReference;
import org.eclipse.emf.ecore.EStructuralFeature;
import org.eclipse.emf.ecore.EcoreFactory;
import org.eclipse.emf.ecore.InternalEObject;
import org.eclipse.emf.ecore.util.BasicSettingDelegate;
import org.eclipse.emf.ecore.util.EcoreEList;
import org.eclipse.emf.ecore.util.EcoreUtil;

/**
 * Computes Capella derived features on a dynamically loaded model.
 * <p>
 * Capella implements its derived features in Java. Their definition is also stored in the
 * metamodel as an annotation (source {@value #SOURCE}, details {@code viatra.variant} and
 * {@code viatra.expression}). This class interprets those definitions:
 * <ul>
 * <li>{@code alias}: a navigation path such as {@code functionalAllocations.function};</li>
 * <li>{@code opposite}: the inverse of the named reference;</li>
 * <li>{@code patternbody} / {@code freeform}: VIATRA pattern bodies made of path constraints
 * {@code Type.feature(a, b)}, type constraints {@code Type(x)}, {@code ==} / {@code !=}
 * and pattern calls {@code find} / {@code neg find};</li>
 * </ul>
 * Anything else (e.g. {@code check}, aggregators) is reported as unsupported:
 * the feature then evaluates to empty and its name is recorded in {@link #unsupportedUsed}.
 */
public final class DerivedFeatures {

	public static final String SOURCE = "http://www.polarsys.org/capella/derived";

	/** Derived features that were evaluated but could not be computed (cleared per query). */
	public static final Set<String> unsupportedUsed = new TreeSet<>();

	private static final Map<EStructuralFeature, Definition> DEFINITIONS = new HashMap<>();

	private static ModelIndex index;

	/**
	 * Derived features whose metamodel definition is missing or differs from Capella, written after the Capella Java
	 * helpers (org.polarsys.capella.core.data.helpers) that compute them.
	 */
	private static final Map<String, String[]> HELPERS = Map.ofEntries(
			// PhysicalLinkHelper -> PhysicalLinkExt.getSourcePort / getTargetPort
			Map.entry("cs::PhysicalLink.sourcePhysicalPort", new String[] {"linkEndPort", "0" }),
			Map.entry("cs::PhysicalLink.targetPhysicalPort", new String[] {"linkEndPort", "1" }),
			// SystemComponentHelper.getCapabilityInvolvements: involvingInvolvements of type CapabilityInvolvement
			Map.entry("ctx::SystemComponent.capabilityInvolvements", new String[] {"alias", "involvingInvolvements" }),
			// AbstractPhysicalArtifactHelper: sources of incoming PhysicalArtifactRealizations (the VIATRA
			// definition reads allocatingComponent, which is empty for configuration items)
			Map.entry("cs::AbstractPhysicalArtifact.allocatorConfigurationItems", new String[] {"alias", "incomingTraces.sourceElement" }),
			// ComponentPortHelper: ends of delegation exchanges that are ports themselves (an exchange
			// end on a part is not resolved to its port, unlike the VIATRA definition)
			Map.entry("fa::ComponentPort.delegatedComponentPorts", new String[] {"patternbody",
					"ComponentPort.outgoingInformationFlows(self, ce); ComponentExchange.kind(ce, ::DELEGATION); ComponentExchange.target(ce, target);" }),
			Map.entry("fa::ComponentPort.delegatingComponentPorts", new String[] {"patternbody",
					"ComponentPort.incomingInformationFlows(self, ce); ComponentExchange.kind(ce, ::DELEGATION); ComponentExchange.source(ce, target);" }),
			// LogicalComponentHelper, PhysicalComponentHelper, SystemComponentHelper, EntityHelper:
			// realizedComponents / realizingComponents filtered by type (the VIATRA definitions read
			// another feature or do not filter)
			Map.entry("la::LogicalComponent.realizingPhysicalComponents", new String[] {"patternbody",
					"Component.realizingComponents(self, target); PhysicalComponent(target);" }),
			Map.entry("la::LogicalComponent.realizedSystemComponents", new String[] {"patternbody",
					"Component.realizedComponents(self, target); SystemComponent(target);" }),
			Map.entry("pa::PhysicalComponent.realizedLogicalComponents", new String[] {"patternbody",
					"Component.realizedComponents(self, target); LogicalComponent(target);" }),
			Map.entry("ctx::SystemComponent.realizedEntities", new String[] {"patternbody",
					"Component.realizedComponents(self, target); Entity(target);" }),
			Map.entry("ctx::SystemComponent.realizingLogicalComponents", new String[] {"patternbody",
					"Component.realizingComponents(self, target); LogicalComponent(target);" }),
			Map.entry("oa::Entity.realizingSystemComponents", new String[] {"patternbody",
					"Component.realizingComponents(self, target); SystemComponent(target);" }));

	private DerivedFeatures() {
	}

	/** Registers the setting delegate on every derived feature of the given packages. */
	public static void install(Collection<EPackage> packages) {
		EStructuralFeature.Internal.SettingDelegate.Factory.Registry.INSTANCE.put(SOURCE,
				(EStructuralFeature.Internal.SettingDelegate.Factory) Delegate::new);
		for (EPackage p : packages) {
			EcoreUtil.setSettingDelegates(p, Collections.singletonList(SOURCE));
			for (EClassifier c : p.getEClassifiers()) {
				if (c instanceof EClass) {
					for (EStructuralFeature f : ((EClass) c).getEStructuralFeatures()) {
						if (f.isDerived()) {
							EAnnotation a = f.getEAnnotation(SOURCE);
							if (a == null) {
								a = EcoreFactory.eINSTANCE.createEAnnotation();
								a.setSource(SOURCE);
								a.getDetails().put("viatra.variant", "missing");
								f.getEAnnotations().add(a);
							}
							String[] helper = HELPERS.get(qualifiedName(f));
							DEFINITIONS.put(f, helper != null ? new Definition(f, helper[0], helper[1])
									: new Definition(f, a.getDetails().get("viatra.variant"),
											a.getDetails().get("viatra.expression")));
						}
					}
				}
			}
		}
	}

	public static void setIndex(ModelIndex modelIndex) {
		index = modelIndex;
	}

	public static Map<String, Integer> definitionStats() {
		Map<String, Integer> stats = new LinkedHashMap<>();
		for (Definition d : DEFINITIONS.values()) {
			String k = d.supported ? d.variant : "unsupported (" + d.variant + ")";
			stats.merge(k, 1, Integer::sum);
		}
		return stats;
	}

	public static List<String> unsupportedDefinitions() {
		List<String> out = new ArrayList<>();
		for (Definition d : DEFINITIONS.values()) {
			if (!d.supported) {
				out.add(qualifiedName(d.feature) + " [" + d.variant + "] " + d.reason);
			}
		}
		Collections.sort(out);
		return out;
	}

	static String qualifiedName(EStructuralFeature f) {
		return f.getEContainingClass().getEPackage().getName() + "::" + f.getEContainingClass().getName()
				+ "." + f.getName();
	}

	// ------------------------------------------------------------------------------------------

	/** EMF setting delegate computing the value of one derived feature. */
	static final class Delegate extends BasicSettingDelegate.Stateless {

		Delegate(EStructuralFeature feature) {
			super(feature);
		}

		@Override
		protected Object get(InternalEObject owner, boolean resolve, boolean coreType) {
			List<Object> values = compute(owner, eStructuralFeature);
			if (eStructuralFeature.isMany()) {
				return new EcoreEList.UnmodifiableEList<>(owner, eStructuralFeature, values.size(),
						values.toArray());
			}
			return values.isEmpty() ? null : values.get(0);
		}

		@Override
		protected boolean isSet(InternalEObject owner) {
			return !compute(owner, eStructuralFeature).isEmpty();
		}
	}

	private static final ThreadLocal<Deque<String>> IN_PROGRESS = ThreadLocal.withInitial(ArrayDeque::new);

	static List<Object> compute(EObject owner, EStructuralFeature feature) {
		Definition def = DEFINITIONS.get(feature);
		if (def == null || !def.supported) {
			unsupportedUsed.add(qualifiedName(feature));
			return Collections.emptyList();
		}
		String key = System.identityHashCode(owner) + "/" + feature.getName();
		Deque<String> stack = IN_PROGRESS.get();
		if (stack.contains(key)) {
			return Collections.emptyList(); // recursive definition: stop
		}
		stack.push(key);
		try {
			Set<Object> raw = def.evaluate(owner);
			List<Object> out = new ArrayList<>();
			EClassifier type = feature.getEType();
			for (Object o : raw) {
				if (o != null && (type == null || type.isInstance(o) || !(o instanceof EObject))) {
					out.add(o);
				}
			}
			return out;
		} finally {
			stack.pop();
		}
	}

	// ------------------------------------------------------------------------------------------

	static Collection<Object> navigate(Object source, String featureName) {
		if (!(source instanceof EObject)) {
			return Collections.emptyList();
		}
		EObject o = (EObject) source;
		EStructuralFeature f = o.eClass().getEStructuralFeature(featureName);
		if (f == null) {
			return Collections.emptyList();
		}
		Object v = o.eGet(f);
		if (v == null) {
			return Collections.emptyList();
		}
		if (v instanceof Collection) {
			return new ArrayList<>((Collection<?>) v);
		}
		return Collections.singletonList(v);
	}

	static Collection<Object> navigatePath(Object source, List<String> path) {
		Collection<Object> current = Collections.singletonList(source);
		for (String step : path) {
			Collection<Object> next = new LinkedHashSet<>();
			for (Object o : current) {
				next.addAll(navigate(o, step));
			}
			current = next;
		}
		return current;
	}

	static boolean isKindOf(Object o, String className) {
		if (!(o instanceof EObject)) {
			return false;
		}
		EClass c = ((EObject) o).eClass();
		if (c.getName().equals(className)) {
			return true;
		}
		for (EClass s : c.getEAllSuperTypes()) {
			if (s.getName().equals(className)) {
				return true;
			}
		}
		return false;
	}

	static boolean sameValue(Object a, Object b) {
		if (a == b) {
			return true;
		}
		if (a == null || b == null) {
			return false;
		}
		if (a instanceof Enumerator && b instanceof String) {
			return ((Enumerator) a).getLiteral().equals(b) || ((Enumerator) a).getName().equals(b);
		}
		if (a instanceof Number && b instanceof Number) {
			return ((Number) a).doubleValue() == ((Number) b).doubleValue();
		}
		return a.equals(b);
	}

	// ------------------------------------------------------------------------------------------

	/** Parsed definition of one derived feature. */
	static final class Definition {
		final EStructuralFeature feature;

		final String variant;

		final String expression;

		boolean supported = true;

		String reason = "";

		List<String> aliasPath;

		String oppositeName;

		PatternSet patterns;

		Definition(EStructuralFeature feature, String variant, String expression) {
			this.feature = feature;
			this.variant = variant == null ? "missing" : variant;
			// VIATRA escapes keywords used as names with ^ (e.g. ^super)
			this.expression = expression == null ? "" : expression.replace("^", "");
			try {
				parse();
			} catch (UnsupportedOperationException e) {
				supported = false;
				reason = e.getMessage();
			}
		}

		private void parse() {
			switch (variant) {
				case "alias":
					String first = expression.trim().split("\\s+")[0];
					if (!first.matches("\\w+(\\.\\w+)*")) {
						throw new UnsupportedOperationException("alias expression: " + expression);
					}
					aliasPath = List.of(first.split("\\."));
					break;
				case "opposite":
					oppositeName = expression.trim();
					if (!oppositeName.matches("\\w+")) {
						throw new UnsupportedOperationException("opposite expression: " + expression);
					}
					break;
				case "patternbody":
				case "freeform":
					patterns = PatternParser.parse(expression);
					break;
				case "linkEndPort":
					break;
				default:
					throw new UnsupportedOperationException("no definition in the metamodel");
			}
		}

		Set<Object> evaluate(EObject owner) {
			switch (variant) {
				case "alias":
					return new LinkedHashSet<>(navigatePath(owner, aliasPath));
				case "opposite":
					return new LinkedHashSet<>(index.inverse(owner, oppositeName, (EClass) feature.getEType()));
				case "linkEndPort":
					// end i of linkEnds: a port itself, or the port of a PhysicalLinkEnd
					List<Object> ends = new ArrayList<>(navigate(owner, "linkEnds"));
					int i = Integer.parseInt(expression);
					Set<Object> port = new LinkedHashSet<>();
					if (ends.size() > i) {
						Object end = ends.get(i);
						if (isKindOf(end, "PhysicalLinkEnd")) {
							port.addAll(navigate(end, "port"));
						} else {
							port.add(end);
						}
					}
					return port;
				default:
					return patterns.call(patterns.main, owner);
			}
		}
	}

	// ------------------------------------------------------------------------------------------

	/** One constraint of a pattern body. */
	static final class Constraint {
		enum Kind {
			PATH, TYPE, EQUAL, NOT_EQUAL, FIND
		}

		Kind kind;

		String typeName;

		List<String> path;

		String a;

		String b;

		Object literal; // when b is a literal value

		boolean hasLiteral;

		String patternName; // FIND

		boolean transitive; // FIND with +

		boolean negated; // neg find

		@Override
		public String toString() {
			return kind + " " + typeName + " " + path + " " + patternName + " " + a + " " + b;
		}
	}

	/** A named pattern with two parameters (input, output) and alternative bodies. */
	static final class PatternDef {
		String name;

		String in;

		String out;

		List<List<Constraint>> bodies = new ArrayList<>();
	}

	/** The patterns of one definition: the main one and its private helpers. */
	static final class PatternSet {
		PatternDef main;

		final Map<String, PatternDef> byName = new HashMap<>();

		/** Values of the pattern's second parameter when its first parameter is {@code input}. */
		Set<Object> call(PatternDef p, Object input) {
			Set<Object> out = new LinkedHashSet<>();
			for (List<Constraint> body : p.bodies) {
				Map<String, Object> binding = new HashMap<>();
				binding.put(p.in, input);
				PatternSolver.solve(this, p.out, body, binding, out);
			}
			return out;
		}

		Set<Object> callTransitive(PatternDef p, Object input) {
			Set<Object> result = new LinkedHashSet<>();
			Deque<Object> todo = new ArrayDeque<>(call(p, input));
			while (!todo.isEmpty()) {
				Object o = todo.pop();
				if (result.add(o)) {
					todo.addAll(call(p, o));
				}
			}
			return result;
		}
	}

	/** Parser for the subset of VIATRA pattern syntax used by Capella derived features. */
	static final class PatternParser {
		private static final Pattern HEADER = Pattern.compile(
				"(?:private\\s+)?pattern\\s+(\\w+)\\s*\\(\\s*(\\w+)\\s*:\\s*\\w+\\s*,\\s*(\\w+)\\s*:\\s*\\w+\\s*\\)\\s*\\{");

		private static final Pattern PATH = Pattern.compile("^(\\w+)((?:\\.\\w+)+)\\s*\\(\\s*(\\w+)\\s*,\\s*(.+?)\\s*\\)$");

		private static final Pattern TYPE = Pattern.compile("^(\\w+)\\s*\\(\\s*(\\w+)\\s*\\)$");

		private static final Pattern EQ = Pattern.compile("^(\\w+)\\s*(==|!=)\\s*(\\w+)$");

		private static final Pattern FIND = Pattern.compile(
				"^(neg\\s+)?find\\s+(\\w+)(\\+)?\\s*\\(\\s*(\\w+)\\s*,\\s*(\\w+)\\s*\\)$");

		static PatternSet parse(String expression) {
			String text = expression.replace("\r", "\n").replaceAll("//[^\n]*", "");
			PatternSet set = new PatternSet();
			Matcher h = HEADER.matcher(text);
			List<int[]> spans = new ArrayList<>();
			List<String[]> headers = new ArrayList<>();
			while (h.find()) {
				spans.add(new int[] {h.start(), h.end() });
				headers.add(new String[] {h.group(1), h.group(2), h.group(3) });
			}
			if (spans.isEmpty()) {
				if (text.contains("pattern ")) {
					throw new UnsupportedOperationException("pattern header not understood");
				}
				PatternDef p = new PatternDef(); // a bare body: parameters are self and target
				p.name = "main";
				p.in = "self";
				p.out = "target";
				p.bodies = parseBodies(text);
				set.main = p;
				set.byName.put(p.name, p);
				return set;
			}
			for (int i = 0; i < spans.size(); i++) {
				int end = i + 1 < spans.size() ? spans.get(i + 1)[0] : text.length();
				String body = text.substring(spans.get(i)[1], end);
				int last = body.lastIndexOf('}');
				if (last >= 0) {
					body = body.substring(0, last);
				}
				PatternDef p = new PatternDef();
				p.name = headers.get(i)[0];
				p.in = headers.get(i)[1];
				p.out = headers.get(i)[2];
				p.bodies = parseBodies(body);
				set.byName.put(p.name, p);
				if (set.main == null) {
					set.main = p;
				}
			}
			for (PatternDef p : set.byName.values()) {
				for (List<Constraint> body : p.bodies) {
					for (Constraint c : body) {
						if (c.kind == Constraint.Kind.FIND && !set.byName.containsKey(c.patternName)) {
							throw new UnsupportedOperationException("unknown pattern " + c.patternName);
						}
					}
				}
			}
			return set;
		}

		private static List<List<Constraint>> parseBodies(String text) {
			List<List<Constraint>> bodies = new ArrayList<>();
			for (String body : text.split("\\}\\s*or\\s*\\{")) {
				List<Constraint> constraints = new ArrayList<>();
				for (String raw : body.split("[;\\n]")) {
					String c = raw.trim();
					if (c.isEmpty() || c.equals("{") || c.equals("}")) {
						continue;
					}
					constraints.add(parseConstraint(c));
				}
				if (!constraints.isEmpty()) {
					bodies.add(constraints);
				}
			}
			if (bodies.isEmpty()) {
				throw new UnsupportedOperationException("empty pattern");
			}
			return bodies;
		}

		private static Constraint parseConstraint(String c) {
			Constraint k = new Constraint();
			Matcher m = FIND.matcher(c);
			if (m.matches()) {
				k.kind = Constraint.Kind.FIND;
				k.negated = m.group(1) != null;
				k.patternName = m.group(2);
				k.transitive = m.group(3) != null;
				k.a = m.group(4);
				k.b = m.group(5);
				return k;
			}
			m = PATH.matcher(c);
			if (m.matches()) {
				k.kind = Constraint.Kind.PATH;
				k.typeName = m.group(1);
				k.path = List.of(m.group(2).substring(1).split("\\."));
				k.a = m.group(3);
				String b = m.group(4);
				if (b.matches("[A-Za-z_]\\w*") && !b.equals("true") && !b.equals("false")) {
					k.b = b;
				} else {
					k.hasLiteral = true;
					k.literal = literal(b);
				}
				return k;
			}
			m = TYPE.matcher(c);
			if (m.matches()) {
				k.kind = Constraint.Kind.TYPE;
				k.typeName = m.group(1);
				k.a = m.group(2);
				return k;
			}
			m = EQ.matcher(c);
			if (m.matches()) {
				k.kind = m.group(2).equals("==") ? Constraint.Kind.EQUAL : Constraint.Kind.NOT_EQUAL;
				k.a = m.group(1);
				k.b = m.group(3);
				return k;
			}
			throw new UnsupportedOperationException("constraint not supported: " + c);
		}

		private static Object literal(String b) {
			if (b.equals("true") || b.equals("false")) {
				return Boolean.valueOf(b);
			}
			if (b.matches("-?\\d+")) {
				return Integer.valueOf(b);
			}
			if (b.matches("-?\\d+\\.\\d+")) {
				return Double.valueOf(b);
			}
			if (b.matches("\".*\"|'.*'")) {
				return b.substring(1, b.length() - 1);
			}
			if (b.matches("\\w*::\\w+")) {
				return b.substring(b.indexOf("::") + 2); // enum literal, e.g. ::ACCESS
			}
			throw new UnsupportedOperationException("literal not supported: " + b);
		}
	}

	/** Backtracking solver for pattern bodies; collects the values bound to the output variable. */
	static final class PatternSolver {

		static void solve(PatternSet set, String outVar, List<Constraint> remaining, Map<String, Object> binding,
				Set<Object> out) {
			if (remaining.isEmpty()) {
				Object t = binding.get(outVar);
				if (t != null) {
					out.add(t);
				}
				return;
			}
			Constraint next = pick(remaining, binding);
			List<Constraint> rest = new ArrayList<>(remaining);
			rest.remove(next);
			switch (next.kind) {
				case TYPE:
					if (binding.containsKey(next.a)) {
						if (isKindOf(binding.get(next.a), next.typeName)) {
							solve(set, outVar, rest, binding, out);
						}
					} else {
						for (EObject o : index.instancesOf(next.typeName)) {
							bindAndSolve(set, outVar, next.a, o, rest, binding, out);
						}
					}
					break;
				case EQUAL:
				case NOT_EQUAL:
					boolean hasA = binding.containsKey(next.a);
					boolean hasB = binding.containsKey(next.b);
					if (hasA && hasB) {
						boolean eq = binding.get(next.a) == binding.get(next.b);
						if (eq == (next.kind == Constraint.Kind.EQUAL)) {
							solve(set, outVar, rest, binding, out);
						}
					} else if (next.kind == Constraint.Kind.EQUAL) {
						String bound = hasA ? next.a : next.b;
						String free = hasA ? next.b : next.a;
						bindAndSolve(set, outVar, free, binding.get(bound), rest, binding, out);
					}
					break;
				case FIND:
					solveFind(set, outVar, next, rest, binding, out);
					break;
				default:
					solvePath(set, outVar, next, rest, binding, out);
			}
		}

		private static void solveFind(PatternSet set, String outVar, Constraint c, List<Constraint> rest,
				Map<String, Object> binding, Set<Object> out) {
			if (!binding.containsKey(c.a)) {
				throw new IllegalStateException("find with unbound first argument: " + c);
			}
			PatternDef p = set.byName.get(c.patternName);
			Object in = binding.get(c.a);
			Set<Object> values = c.transitive ? set.callTransitive(p, in) : set.call(p, in);
			boolean anyB = c.b.equals("_");
			if (c.negated) {
				boolean matches = anyB ? !values.isEmpty()
						: binding.containsKey(c.b) && values.contains(binding.get(c.b));
				if (!matches) {
					solve(set, outVar, rest, binding, out);
				}
			} else if (binding.containsKey(c.b)) {
				if (values.contains(binding.get(c.b))) {
					solve(set, outVar, rest, binding, out);
				}
			} else {
				for (Object v : values) {
					bindAndSolve(set, outVar, c.b, v, rest, binding, out);
				}
			}
		}

		private static void solvePath(PatternSet set, String outVar, Constraint c, List<Constraint> rest,
				Map<String, Object> binding, Set<Object> out) {
			if (binding.containsKey(c.a)) {
				Object src = binding.get(c.a);
				if (!isKindOf(src, c.typeName)) {
					return;
				}
				Collection<Object> values = navigatePath(src, c.path);
				if (c.hasLiteral) {
					for (Object v : values) {
						if (sameValue(v, c.literal)) {
							solve(set, outVar, rest, binding, out);
							return;
						}
					}
				} else if (binding.containsKey(c.b)) {
					if (values.contains(binding.get(c.b))) {
						solve(set, outVar, rest, binding, out);
					}
				} else {
					for (Object v : values) {
						bindAndSolve(set, outVar, c.b, v, rest, binding, out);
					}
				}
			} else {
				// only the target side is bound: walk backwards
				Object b = binding.get(c.b);
				for (EObject s : index.sourcesOf(b, c.typeName, c.path)) {
					bindAndSolve(set, outVar, c.a, s, rest, binding, out);
				}
			}
		}

		private static void bindAndSolve(PatternSet set, String outVar, String var, Object value,
				List<Constraint> rest, Map<String, Object> binding, Set<Object> out) {
			if (var.equals("_")) {
				solve(set, outVar, rest, binding, out);
				return;
			}
			Map<String, Object> b2 = new HashMap<>(binding);
			b2.put(var, value);
			solve(set, outVar, rest, b2, out);
		}

		private static Constraint pick(List<Constraint> cs, Map<String, Object> binding) {
			Constraint fallback = null;
			for (Constraint c : cs) {
				switch (c.kind) {
					case PATH:
						if (binding.containsKey(c.a)) {
							return c;
						}
						if (!c.hasLiteral && binding.containsKey(c.b) && fallback == null) {
							fallback = c;
						}
						break;
					case TYPE:
						if (binding.containsKey(c.a)) {
							return c;
						}
						break;
					case FIND:
						// a negated find must wait until its variables are bound
						if (binding.containsKey(c.a) && (!c.negated || c.b.equals("_") || binding.containsKey(c.b))) {
							return c;
						}
						break;
					default:
						if (binding.containsKey(c.a) || binding.containsKey(c.b)) {
							return c;
						}
				}
			}
			if (fallback != null) {
				return fallback;
			}
			for (Constraint c : cs) {
				if (c.kind == Constraint.Kind.TYPE) {
					return c; // enumerate instances
				}
			}
			throw new IllegalStateException("pattern cannot be solved: " + cs);
		}
	}

	// ------------------------------------------------------------------------------------------

	/** Inverse references and instances by class name, computed once after loading. */
	public static final class ModelIndex {
		private final Map<EObject, List<EStructuralFeature.Setting>> inverse = new HashMap<>();

		private final Map<String, List<EObject>> byClassName = new HashMap<>();

		public ModelIndex(Iterable<EObject> allObjects) {
			for (EObject o : allObjects) {
				Set<String> names = new HashSet<>();
				names.add(o.eClass().getName());
				for (EClass s : o.eClass().getEAllSuperTypes()) {
					names.add(s.getName());
				}
				for (String n : names) {
					byClassName.computeIfAbsent(n, k -> new ArrayList<>()).add(o);
				}
				for (EReference r : o.eClass().getEAllReferences()) {
					if (r.isDerived() || r.isContainment() || r.isContainer() || r.isTransient()) {
						continue;
					}
					Object v = o.eGet(r, false);
					if (v instanceof Collection) {
						for (Object t : (Collection<?>) v) {
							add(t, o, r);
						}
					} else if (v != null) {
						add(v, o, r);
					}
				}
			}
		}

		private void add(Object target, EObject source, EReference ref) {
			if (target instanceof EObject) {
				EObject t = (EObject) target;
				if (t.eIsProxy()) {
					t = EcoreUtil.resolve(t, source);
				}
				inverse.computeIfAbsent(t, k -> new ArrayList<>())
						.add(((InternalEObject) source).eSetting(ref));
			}
		}

		/** Non-containment, non-derived references pointing at the object (like Sirius' cross referencer). */
		public Collection<EStructuralFeature.Setting> settings(EObject target) {
			return inverse.getOrDefault(target, Collections.emptyList());
		}

		public List<EObject> instancesOf(String className) {
			return byClassName.getOrDefault(className, Collections.emptyList());
		}

		/** Objects whose feature {@code name} contains {@code target}. */
		Collection<Object> inverse(EObject target, String name, EClass sourceType) {
			Set<Object> out = new LinkedHashSet<>();
			if (target.eContainmentFeature() != null && target.eContainmentFeature().getName().equals(name)) {
				out.add(target.eContainer());
			}
			for (EStructuralFeature.Setting s : settings(target)) {
				if (s.getEStructuralFeature().getName().equals(name)) {
					out.add(s.getEObject());
				}
			}
			// derived reference on the other side: check candidates forward
			EStructuralFeature other = sourceType == null ? null : sourceType.getEStructuralFeature(name);
			if (other != null && other.isDerived()) {
				for (EObject c : instancesOf(sourceType.getName())) {
					if (navigate(c, name).contains(target)) {
						out.add(c);
					}
				}
			}
			return out;
		}

		/** Objects of the given class from which {@code path} reaches {@code target}. */
		Collection<EObject> sourcesOf(Object target, String className, List<String> path) {
			List<EObject> out = new ArrayList<>();
			if (path.size() == 1 && target instanceof EObject) {
				EObject t = (EObject) target;
				String name = path.get(0);
				EObject container = t.eContainer();
				if (container != null && t.eContainmentFeature().getName().equals(name)
						&& isKindOf(container, className)) {
					out.add(container);
					return out;
				}
				boolean indexed = false;
				for (EStructuralFeature.Setting s : settings(t)) {
					if (s.getEStructuralFeature().getName().equals(name)) {
						indexed = true;
						if (isKindOf(s.getEObject(), className)) {
							out.add(s.getEObject());
						}
					}
				}
				if (indexed) {
					return out;
				}
			}
			for (EObject c : instancesOf(className)) {
				if (navigatePath(c, path).contains(target)) {
					out.add(c);
				}
			}
			return out;
		}
	}
}
