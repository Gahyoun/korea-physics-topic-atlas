import fixedAxes from './stemm-data/cluster-colors/axes.js';

export const unassignedColor = '#87919e';

export function clusterColor(strip, id) {
  if (!strip || !Number.isInteger(id) || id < 0) return unassignedColor;
  const value = strip.slice(6 * id, 6 * id + 6).trim();
  return value ? '#' + value : unassignedColor;
}

export function axisColor(method, sample, id) {
  return clusterColor(fixedAxes[method+'-'+sample], id);
}

export function colorSwatch(color) {
  const dot = document.createElement('i');
  dot.className = 'atlas-cluster-swatch';
  dot.style.backgroundColor = color;
  dot.setAttribute('aria-hidden','true');
  return dot;
}
