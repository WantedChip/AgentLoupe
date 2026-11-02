import * as THREE from 'three';
import { createParticleMaterial, THEME_COLORS } from './TSLMaterials';

export interface SplineEdgeData {
  start: [number, number, number];
  end: [number, number, number];
  color?: number;
  curveHeight?: number;
  particleCount?: number;
  speed?: number;
}

export class SplineFlow {
  public curve: THREE.QuadraticBezierCurve3;
  public lineMesh: THREE.Line;
  public particlePoints: THREE.Points;
  private particleCount: number;
  private particleProgress: Float32Array;
  private speed: number;

  constructor(scene: THREE.Scene, config: SplineEdgeData) {
    const startVec = new THREE.Vector3(...config.start);
    const endVec = new THREE.Vector3(...config.end);
    const midX = (startVec.x + endVec.x) / 2;
    const midY = (startVec.y + endVec.y) / 2 + (config.curveHeight ?? 0.8);
    const midZ = (startVec.z + endVec.z) / 2;
    const controlPoint = new THREE.Vector3(midX, midY, midZ);

    this.curve = new THREE.QuadraticBezierCurve3(startVec, controlPoint, endVec);
    this.particleCount = config.particleCount ?? 45;
    this.speed = config.speed ?? 0.008;

    // Line geometry for spline edge
    const points = this.curve.getPoints(50);
    const lineGeo = new THREE.BufferGeometry().setFromPoints(points);
    const lineMat = new THREE.LineBasicMaterial({
      color: config.color ?? THEME_COLORS.splineEdge,
      transparent: true,
      opacity: 0.35,
    });
    this.lineMesh = new THREE.Line(lineGeo, lineMat);
    scene.add(this.lineMesh);

    // Particle geometry
    const particlePositions = new Float32Array(this.particleCount * 3);
    this.particleProgress = new Float32Array(this.particleCount);

    for (let i = 0; i < this.particleCount; i++) {
      this.particleProgress[i] = Math.random();
      const pos = this.curve.getPoint(this.particleProgress[i]);
      particlePositions[i * 3] = pos.x;
      particlePositions[i * 3 + 1] = pos.y;
      particlePositions[i * 3 + 2] = pos.z;
    }

    const particleGeo = new THREE.BufferGeometry();
    particleGeo.setAttribute('position', new THREE.BufferAttribute(particlePositions, 3));
    const particleMat = createParticleMaterial(config.color ?? THEME_COLORS.cyanTelemetry, 0.08);

    this.particlePoints = new THREE.Points(particleGeo, particleMat);
    scene.add(this.particlePoints);
  }

  public update(delta: number = 0.016): void {
    const posAttr = this.particlePoints.geometry.getAttribute('position') as THREE.BufferAttribute;
    const positions = posAttr.array as Float32Array;

    for (let i = 0; i < this.particleCount; i++) {
      this.particleProgress[i] += this.speed * (delta / 0.016);
      if (this.particleProgress[i] > 1) {
        this.particleProgress[i] = 0;
      }
      const point = this.curve.getPoint(this.particleProgress[i]);
      positions[i * 3] = point.x;
      positions[i * 3 + 1] = point.y;
      positions[i * 3 + 2] = point.z;
    }

    posAttr.needsUpdate = true;
  }

  public destroy(scene: THREE.Scene): void {
    scene.remove(this.lineMesh);
    scene.remove(this.particlePoints);
    this.lineMesh.geometry.dispose();
    this.particlePoints.geometry.dispose();
  }
}
