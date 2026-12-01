// Synthetic dataset taxonomy from data/DATASET_METADATA.md, not site asset names.
export function featureLabel(raw: string): string {
  let match = /^F_PU(\d+)$/.exec(raw);
  if (match) return `Dataset pump PU${match[1]} flow (${raw}), L/s`;
  match = /^L_T(\d+)$/.exec(raw);
  if (match) return `Dataset tank T${match[1]} level (${raw}), m`;
  match = /^P_J(\d+)$/.exec(raw);
  if (match) return `Dataset junction J${match[1]} pressure (${raw}), bar`;
  const known: Record<string, string> = {
    F_V2: 'Dataset valve V2 flow, L/s', turbidity_ntu: 'Turbidity, NTU',
    free_chlorine_mg_l: 'Free chlorine, mg/L', global_active_power_kw: 'Active power, kW',
    global_reactive_power_kvar: 'Reactive power, kvar', voltage_v: 'Voltage, V',
    current_a: 'Current, A', power_factor: 'Power factor', frequency_hz: 'Frequency, Hz',
    thd_percent: 'Total harmonic distortion, %', substation_temp_c: 'Substation temperature, °C',
  };
  return known[raw] ? `${known[raw]} (${raw})` : `${raw} (model feature identifier)`;
}
