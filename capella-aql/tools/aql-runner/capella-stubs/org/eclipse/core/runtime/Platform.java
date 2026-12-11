package org.eclipse.core.runtime;
/** Oracle stub: the adapter manager is set by the oracle's main class. */
public final class Platform {
  public static IAdapterManager adapterManager;
  public static IAdapterManager getAdapterManager() { return adapterManager; }
  public static IBundleGroupProvider[] getBundleGroupProviders() { return new IBundleGroupProvider[0]; }
}
