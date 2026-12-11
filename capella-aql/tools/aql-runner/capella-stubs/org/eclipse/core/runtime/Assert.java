package org.eclipse.core.runtime;
public final class Assert {
  public static boolean isNotNull(Object o) { if (o == null) throw new IllegalArgumentException(); return true; }
  public static boolean isNotNull(Object o, String m) { if (o == null) throw new IllegalArgumentException(m); return true; }
  public static boolean isTrue(boolean b) { if (!b) throw new IllegalArgumentException(); return true; }
  public static boolean isTrue(boolean b, String m) { if (!b) throw new IllegalArgumentException(m); return true; }
  public static boolean isLegal(boolean b) { return isTrue(b); }
  public static boolean isLegal(boolean b, String m) { return isTrue(b, m); }
}
