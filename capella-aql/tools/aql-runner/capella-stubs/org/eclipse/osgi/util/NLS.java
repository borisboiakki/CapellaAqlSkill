package org.eclipse.osgi.util;
public abstract class NLS {
  public static void initializeMessages(String bundleName, Class<?> clazz) {}
  public static String bind(String message, Object... bindings) { return message; }
  public static String bind(String message, Object binding) { return message; }
  public static String bind(String message, Object b1, Object b2) { return message; }
}
