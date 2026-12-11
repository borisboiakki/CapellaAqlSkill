package org.polarsys.capella.common.helpers;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.List;
import org.eclipse.emf.ecore.EClass;
import org.eclipse.emf.ecore.EObject;
import org.eclipse.emf.ecore.EReference;
import org.eclipse.emf.ecore.EStructuralFeature.Setting;
import org.eclipse.emf.ecore.util.ECrossReferenceAdapter;

/**
 * Oracle replacement of Capella's EObjectExt: the same getReferencers API, on the plain EMF
 * ECrossReferenceAdapter that Capella's semantic cross-referencer extends.
 */
public class EObjectExt {
  public static ECrossReferenceAdapter crossReferencer;

  public static List<EObject> getReferencers(EObject ref, EClass metaClass, EReference eRef) {
    List<EObject> r = new ArrayList<>();
    for (EObject o : EObjectExt.<EObject>getReferencers(ref, eRef)) {
      if (o.eClass().equals(metaClass) || o.eClass().getEAllSuperTypes().contains(metaClass)) r.add(o);
    }
    return r;
  }

  public static List<EObject> getReferencers(EObject ref) {
    return getReferencers(ref, (EReference) null);
  }

  @SuppressWarnings("unchecked")
  public static <T extends EObject> List<T> getReferencers(EObject ref, EReference eRef) {
    if (crossReferencer == null) return Collections.emptyList();
    List<T> r = new ArrayList<>();
    Collection<Setting> settings = eRef == null ? crossReferencer.getInverseReferences(ref, true)
        : crossReferencer.getInverseReferences(ref, eRef, true);
    for (Setting s : settings) {
      if (!r.contains(s.getEObject())) r.add((T) s.getEObject());
    }
    return r;
  }

  public static List<EObject> getReferencers(EObject ref, List<EReference> eRefs) {
    List<EObject> r = new ArrayList<>();
    for (EReference e : eRefs) r.addAll(getReferencers(ref, e));
    return r;
  }

  public static String getText(EObject object) {
    return EObjectLabelProviderHelper.getText(object);
  }
}
