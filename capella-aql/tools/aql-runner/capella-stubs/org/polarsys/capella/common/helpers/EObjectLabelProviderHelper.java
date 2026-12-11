package org.polarsys.capella.common.helpers;
import org.eclipse.emf.ecore.EObject;
import org.eclipse.emf.ecore.EStructuralFeature;
/** Oracle stub: label = the name attribute. */
public class EObjectLabelProviderHelper {
  public static String getText(Object o) {
    if (o instanceof EObject) {
      EStructuralFeature f = ((EObject) o).eClass().getEStructuralFeature("name");
      if (f != null) { Object v = ((EObject) o).eGet(f); return v == null ? "" : v.toString(); }
    }
    return String.valueOf(o);
  }
}
