package capella.aql;

import java.io.File;
import java.io.IOException;
import java.lang.reflect.Field;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;
import java.util.stream.Stream;

import org.eclipse.core.runtime.IAdapterManager;
import org.eclipse.core.runtime.Platform;
import org.eclipse.emf.common.util.URI;
import org.eclipse.emf.ecore.EObject;
import org.eclipse.emf.ecore.EPackage;
import org.eclipse.emf.ecore.resource.Resource;
import org.eclipse.emf.ecore.resource.ResourceSet;
import org.eclipse.emf.ecore.resource.impl.ResourceSetImpl;
import org.eclipse.emf.ecore.util.ECrossReferenceAdapter;
import org.eclipse.emf.ecore.xmi.XMLResource;
import org.polarsys.capella.common.helpers.EObjectExt;
import org.polarsys.capella.common.model.helpers.IHelper;

/**
 * Loads a Capella model with Capella's own generated model code and Java helpers, compiled from
 * the Capella sources by scripts/aql_runner.py (capella-classes). Derived features
 * ({@code allocatedFunctions}, {@code subLogicalComponents}, …) and EOperations
 * ({@code getFullLabel()}, …) are therefore computed by the same code as in Capella.
 * <p>
 * The Eclipse platform is replaced by the stubs of tools/aql-runner/capella-stubs: the helper of
 * each element is found from its root EPackage (as the helper extension point does in Capella),
 * and inverse references come from an EMF ECrossReferenceAdapter (Capella's semantic
 * cross-referencer extends it).
 */
final class CapellaModel {

	/** The helper extension point registrations of Capella 7.0 / 7.1 (root nsURI -> helper class). */
	private static final String[][] HELPERS = {
		{"http://www.polarsys.org/capella/common/activity/7.0.0", "org.polarsys.capella.common.data.helpers.activity.ActivityHelper"},
		{"http://www.polarsys.org/capella/common/behavior/7.0.0", "org.polarsys.capella.common.data.helpers.behavior.BehaviorHelper"},
		{"http://www.polarsys.org/capella/common/core/7.0.0", "org.polarsys.capella.common.data.helpers.modellingcore.ModellingCoreHelper"},
		{"http://www.polarsys.org/capella/core/cs/7.0.0", "org.polarsys.capella.core.data.helpers.cs.CompositeStructureHelper"},
		{"http://www.polarsys.org/capella/core/ctx/7.0.0", "org.polarsys.capella.core.data.helpers.ctx.CtxHelper"},
		{"http://www.polarsys.org/capella/core/epbs/7.0.0", "org.polarsys.capella.core.data.helpers.epbs.EpbsHelper"},
		{"http://www.polarsys.org/capella/core/fa/7.0.0", "org.polarsys.capella.core.data.helpers.fa.FunctionalAnalysisHelper"},
		{"http://www.polarsys.org/capella/core/information/7.0.0", "org.polarsys.capella.core.data.helpers.information.InformationHelper"},
		{"http://www.polarsys.org/capella/core/interaction/7.0.0", "org.polarsys.capella.core.data.helpers.interaction.CapellaInteractionHelper"},
		{"http://www.polarsys.org/capella/core/la/7.0.0", "org.polarsys.capella.core.data.helpers.la.LaHelper"},
		{"http://www.polarsys.org/capella/core/common/7.0.0", "org.polarsys.capella.core.data.helpers.capellacommon.CapellaCommonHelper"},
		{"http://www.polarsys.org/capella/core/core/7.0.0", "org.polarsys.capella.core.data.helpers.capellacore.CapellaCoreHelper"},
		{"http://www.polarsys.org/capella/core/modeller/7.0.0", "org.polarsys.capella.core.data.helpers.capellamodeller.CapellaModellerHelper"},
		{"http://www.polarsys.org/capella/core/oa/7.0.0", "org.polarsys.capella.core.data.helpers.oa.OaHelper"},
		{"http://www.polarsys.org/capella/core/pa/7.0.0", "org.polarsys.capella.core.data.helpers.pa.PaHelper"},
		{"http://www.polarsys.org/capella/core/sharedmodel/7.0.0", "org.polarsys.capella.core.data.helpers.sharedmodel.SharedModelHelper"},
	};

	/**
	 * Derived features whose Capella helper is not compiled (the REC/RPL helper needs Capella's
	 * query framework): they evaluate to an empty list and are reported.
	 */
	static final Set<String> unsupportedUsed = new LinkedHashSet<>();

	final Resource resource;
	final List<EPackage> packages;
	final ECrossReferenceAdapter crossReferencer;

	private CapellaModel(Resource resource, List<EPackage> packages, ECrossReferenceAdapter crossReferencer) {
		this.resource = resource;
		this.packages = packages;
		this.crossReferencer = crossReferencer;
	}

	static CapellaModel load(Path capellaClasses, Path model) throws IOException {
		List<EPackage> packages = registerPackages(capellaClasses);
		installHelpers();

		ResourceSet rs = new ResourceSetImpl();
		rs.getResourceFactoryRegistry().getExtensionToFactoryMap().put("*",
				new org.polarsys.capella.core.data.capellamodeller.util.CapellamodellerResourceFactoryImpl());
		Map<Object, Object> options = new HashMap<>();
		options.put(XMLResource.OPTION_RECORD_UNKNOWN_FEATURE, Boolean.TRUE);
		Resource resource = rs.createResource(URI.createFileURI(model.toAbsolutePath().toString()));
		resource.load(options);

		ECrossReferenceAdapter crossReferencer = new ECrossReferenceAdapter();
		EObjectExt.crossReferencer = crossReferencer;
		resource.eAdapters().add(crossReferencer);
		return new CapellaModel(resource, packages, crossReferencer);
	}

	/** Registers every generated EPackage (reading eINSTANCE registers it) and returns them all. */
	private static List<EPackage> registerPackages(Path classes) throws IOException {
		List<String> names;
		try (Stream<Path> w = Files.walk(classes)) {
			names = w.map(p -> classes.relativize(p).toString())
					.filter(p -> p.endsWith("Package.class") && !p.contains("$"))
					.map(p -> p.substring(0, p.length() - ".class".length()).replace(File.separatorChar, '.'))
					.sorted().collect(Collectors.toList());
		}
		Set<EPackage> roots = new LinkedHashSet<>();
		for (String n : names) {
			try {
				Class<?> k = Class.forName(n);
				if (!k.isInterface() || !EPackage.class.isAssignableFrom(k)) {
					continue;
				}
				Field f = k.getField("eINSTANCE");
				EPackage p = (EPackage) f.get(null);
				while (p.getESuperPackage() != null) {
					p = p.getESuperPackage();
				}
				roots.add(p);
			} catch (ReflectiveOperationException e) {
				// not a generated package interface
			}
		}
		List<EPackage> out = new ArrayList<>();
		for (EPackage r : roots) {
			collect(r, out);
		}
		return out;
	}

	private static void collect(EPackage p, List<EPackage> out) {
		out.add(p);
		for (EPackage sub : p.getESubpackages()) {
			collect(sub, out);
		}
	}

	private static void installHelpers() {
		Map<String, IHelper> helpers = new HashMap<>();
		try {
			for (String[] h : HELPERS) {
				helpers.put(h[0], (IHelper) Class.forName(h[1]).getConstructor().newInstance());
			}
		} catch (ReflectiveOperationException e) {
			throw new IllegalStateException("Capella helpers not found: " + e, e);
		}
		IHelper unsupported = (object, feature, annotation) -> {
			unsupportedUsed.add(feature.getEContainingClass().getEPackage().getName() + "::"
					+ feature.getEContainingClass().getName() + "." + feature.getName());
			return feature.isMany() ? Collections.emptyList() : null;
		};
		Platform.adapterManager = new IAdapterManager() {
			@SuppressWarnings("unchecked")
			@Override
			public <T> T getAdapter(Object o, Class<T> type) {
				if (!(o instanceof EObject) || type != IHelper.class) {
					return null;
				}
				EPackage p = ((EObject) o).eClass().getEPackage();
				while (p.getESuperPackage() != null) {
					p = p.getESuperPackage();
				}
				IHelper h = helpers.get(p.getNsURI());
				return (T) (h != null ? h : unsupported);
			}
		};
	}
}
