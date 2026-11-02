import * as THREE from 'three';

/**
 * Visual color tokens for AgentLoupe 3D Scene
 * Consistent with Master Architecture & Design System
 */
export const THEME_COLORS = {
  bg: 0x09090b,
  nodeBase: 0x18181b,
  nodeBorder: 0x27272a,
  cyanTelemetry: 0x06b6d4,
  emeraldTelemetry: 0x10b981,
  roseAnomaly: 0xf43f5e,
  purpleDecision: 0xa855f7,
  amberWarning: 0xf59e0b,
  splineEdge: 0x3f3f46,
  splineEdgeActive: 0x06b6d4,
};

/**
 * Creates glowing materials for graph nodes with custom emissive intensity
 */
export function createNodeMaterial(
  color: number = THEME_COLORS.cyanTelemetry,
  emissiveIntensity: number = 0.8,
  opacity: number = 0.92
): THREE.MeshStandardMaterial {
  return new THREE.MeshStandardMaterial({
    color: THEME_COLORS.nodeBase,
    emissive: new THREE.Color(color),
    emissiveIntensity,
    roughness: 0.2,
    metalness: 0.8,
    transparent: true,
    opacity,
  });
}

/**
 * Creates halo / glow outline material
 */
export function createHaloMaterial(
  color: number = THEME_COLORS.cyanTelemetry,
  opacity: number = 0.35
): THREE.MeshBasicMaterial {
  return new THREE.MeshBasicMaterial({
    color: new THREE.Color(color),
    transparent: true,
    opacity,
    wireframe: true,
  });
}

/**
 * Creates high-performance particle materials for spline flow
 */
export function createParticleMaterial(
  color: number = THEME_COLORS.cyanTelemetry,
  size: number = 0.12
): THREE.PointsMaterial {
  return new THREE.PointsMaterial({
    color: new THREE.Color(color),
    size,
    transparent: true,
    opacity: 0.85,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
}

/**
 * Creates edge line material
 */
export function createEdgeMaterial(
  color: number = THEME_COLORS.splineEdge,
  opacity: number = 0.4
): THREE.LineBasicMaterial {
  return new THREE.LineBasicMaterial({
    color: new THREE.Color(color),
    transparent: true,
    opacity,
    linewidth: 1,
  });
}
