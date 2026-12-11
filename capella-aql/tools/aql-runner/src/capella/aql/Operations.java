package capella.aql;

import java.util.Collection;
import java.util.Collections;

import org.eclipse.emf.ecore.EAnnotation;
import org.eclipse.emf.ecore.EClass;
import org.eclipse.emf.ecore.EClassifier;
import org.eclipse.emf.ecore.EObject;
import org.eclipse.emf.ecore.EOperation;
import org.eclipse.emf.ecore.EPackage;
import org.eclipse.emf.ecore.EStructuralFeature;
import org.eclipse.emf.ecore.EcoreFactory;
import org.eclipse.emf.ecore.util.EcoreUtil;

/**
 * Implements the Capella EOperations that AQL users call, after
 * org.polarsys.capella.common.model.label.LabelRetriever.
 */
public final class Operations {

	public static final String SOURCE = "http://capella-aql-runner/operations";

	public static final String UNNAMED_ELEMENT = "[Unnamed element]";

	private Operations() {
	}

	public static void install(Collection<EPackage> packages) {
		EOperation.Internal.InvocationDelegate.Factory.Registry.INSTANCE.put(SOURCE,
				(EOperation.Internal.InvocationDelegate.Factory) operation -> (target, arguments) -> invoke(operation,
						target));
		for (EPackage p : packages) {
			boolean used = false;
			for (EClassifier c : p.getEClassifiers()) {
				if (c instanceof EClass) {
					for (EOperation op : ((EClass) c).getEOperations()) {
						EAnnotation a = EcoreFactory.eINSTANCE.createEAnnotation();
						a.setSource(SOURCE);
						op.getEAnnotations().add(a);
						used = true;
					}
				}
			}
			if (used) {
				EcoreUtil.setInvocationDelegates(p, Collections.singletonList(SOURCE));
			}
		}
	}

	private static Object invoke(EOperation operation, EObject target) {
		switch (operation.getName()) {
			case "getLabel":
				return getLabel(target);
			case "getFullLabel":
				return getFullPath(target) + getLabel(target);
			case "hasUnnamedLabel":
				return UNNAMED_ELEMENT.equals(getLabel(target));
			default:
				throw new UnsupportedOperationException(operation.getName() + "() is not available outside Capella");
		}
	}

	static String getLabel(EObject o) {
		EStructuralFeature name = o.eClass().getEStructuralFeature("name");
		Object n = name == null ? null : o.eGet(name);
		return n == null || n.toString().isEmpty() ? UNNAMED_ELEMENT : n.toString();
	}

	static String getFullPath(EObject o) {
		EObject c = o.eContainer();
		return c == null ? "/" : getFullPath(c) + getLabel(c) + "/";
	}
}
