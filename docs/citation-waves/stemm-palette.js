// Screen approximations inspired by Pantone's named Colors of the Year.
// https://www.pantone.com/color-of-the-year-2023-countdown-archived
export const emerald = "#009B77"; // Emerald 17-5641, reserved for statistical physics
export const classicBlue = "#0F4C81"; // Classic Blue 19-4052
export const ultraViolet = "#5F4B8B"; // Ultra Violet 18-3838
export const categoryColors = [
  classicBlue, "#BB2649", "#DD4124", ultraViolet, "#007C83", "#B163A3",
  "#4058A5", "#AB274F", "#87A73E", "#FA7268", "#6667AB", "#B24D20",
];
export function axisColor(id, label = "") {
  if (!(id > 0)) return "#87919E";
  if (/statistical physics|statistical mechanics|percolation|통계물리/iu.test(label)) return emerald;
  return categoryColors[(id - 1) % categoryColors.length];
}
