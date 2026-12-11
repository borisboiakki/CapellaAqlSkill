package org.polarsys.capella.common.tools.report.config.registry;
public class ReportManagerRegistry {
  private static final ReportManagerRegistry I = new ReportManagerRegistry();
  public static ReportManagerRegistry getInstance() { return I; }
  public org.apache.log4j.Logger subscribe(String c) { return new org.apache.log4j.Logger(); }
}
