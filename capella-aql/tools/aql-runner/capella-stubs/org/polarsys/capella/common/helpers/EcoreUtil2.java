package org.polarsys.capella.common.helpers;

import java.util.List;
import java.util.function.Predicate;
import org.eclipse.emf.ecore.EClass;
import org.eclipse.emf.ecore.EObject;

/** Oracle copy of the EcoreUtil2 methods the Capella helpers use (same logic as Capella's). */
public class EcoreUtil2 {
  public static EObject getFirstContainer(EObject elt, EClass cls) {
    EObject c = elt == null ? null : elt.eContainer();
    if (c == null) return null;
    return cls.isSuperTypeOf(c.eClass()) ? c : getFirstContainer(c, cls);
  }

  public static EObject getFirstContainer(EObject elt, List<EClass> cls) {
    EObject c = elt == null ? null : elt.eContainer();
    if (c == null) return null;
    for (EClass k : cls) if (k.isSuperTypeOf(c.eClass())) return c;
    return getFirstContainer(c, cls);
  }

  public static EObject getFirstContainer(EObject elt, Predicate<EObject> cond) {
    EObject c = elt == null ? null : elt.eContainer();
    if (c == null) return null;
    return cond.test(c) ? c : getFirstContainer(c, cond);
  }

  private static boolean containedBy(EObject e, Predicate<EObject> cond) {
    if (e == null) return false;
    for (EObject c = e.eContainer(); c != null; c = c.eContainer()) if (cond.test(c)) return true;
    return false;
  }

  public static boolean isContainedBy(EObject e, final Class<?> k) { return k != null && containedBy(e, k::isInstance); }
  public static boolean isContainedBy(EObject e, final EClass k) { return k != null && containedBy(e, c -> k.isSuperTypeOf(c.eClass())); }
  public static boolean isContainedBy(EObject e, final EObject k) { return k != null && containedBy(e, c -> c == k); }
}
