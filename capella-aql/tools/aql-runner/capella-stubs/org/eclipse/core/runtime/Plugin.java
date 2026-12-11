package org.eclipse.core.runtime;
public abstract class Plugin implements org.osgi.framework.BundleActivator {
  public void start(org.osgi.framework.BundleContext c) throws Exception {}
  public void stop(org.osgi.framework.BundleContext c) throws Exception {}
  public org.osgi.framework.Bundle getBundle() { return null; }
  public ILog getLog() { return null; }
}
