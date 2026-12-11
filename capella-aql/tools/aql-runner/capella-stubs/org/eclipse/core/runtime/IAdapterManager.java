package org.eclipse.core.runtime;
public interface IAdapterManager { <T> T getAdapter(Object adaptable, Class<T> adapterType); }
