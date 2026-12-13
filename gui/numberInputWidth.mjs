/** Text width only. Padding, unit and step controls are sized separately. */
export function numberInputWidth(min, max, step, decimalPlaces, value) {
  const [mantissa, exponent = "0"] = String(step).toLowerCase().split("e");
  const stepPlaces = Math.max(0, (mantissa.split(".")[1]?.length ?? 0) - Number(exponent));
  const places = decimalPlaces ?? stepPlaces;
  const fraction = places ? 1 + places : 0;
  const lengths = [min, max].filter(Number.isFinite).map(bound =>
    String(Math.trunc(Math.abs(bound))).length + (bound < 0 ? 1 : 0) + fraction);
  return Math.max(1, String(value ?? "").length, ...lengths) + "ch";
}
