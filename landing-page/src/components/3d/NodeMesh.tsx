import * as THREE from 'three';
import { createNodeMaterial, createHaloMaterial, THEME_COLORS } from './TSLMaterials';

export interface NodeConfig {
  id: string;
  label: string;
  role: 'input' | 'router' | 'tool' | 'evaluator' | 'storage';
  position: [number, number, number];
  color?: number;
  pulseSpeed?: number;
}

export class AgentNode3D {
  public group: THREE.Group;
  public coreMesh: THREE.Mesh;
  public haloMesh: THREE.Mesh;
  public config: NodeConfig;
  private timeOffset: number;
  private baseScale: number;

  constructor(scene: THREE.Scene, config: NodeConfig) {
    this.config = config;
    this.timeOffset = Math.random() * Math.PI * 2;
    this.baseScale = config.role === 'router' ? 0.7 : 0.6;
    this.group = new THREE.Group();
    this.group.position.set(...config.position);

    const primaryColor = config.color ?? (
      config.role === 'router' ? THEME_COLORS.purpleDecision :
      config.role === 'tool' ? THEME_COLORS.emeraldTelemetry :
      config.role === 'evaluator' ? THEME_COLORS.roseAnomaly :
      THEME_COLORS.cyanTelemetry
    );

    // Core geometry (Icosahedron or Dodecahedron for high-tech agent node feel)
    const coreGeo = new THREE.DodecahedronGeometry(this.baseScale, 0);
    const coreMat = createNodeMaterial(primaryColor, 1.2);
    this.coreMesh = new THREE.Mesh(coreGeo, coreMat);
    this.group.add(this.coreMesh);

    // Outer wireframe halo
    const haloGeo = new THREE.IcosahedronGeometry(this.baseScale * 1.45, 1);
    const haloMat = createHaloMaterial(primaryColor, 0.4);
    this.haloMesh = new THREE.Mesh(haloGeo, haloMat);
    this.group.add(this.haloMesh);

    // Optional 2D Canvas Sprite for Node Label
    const sprite = this.createLabelSprite(config.label, primaryColor);
    sprite.position.set(0, -this.baseScale * 1.8, 0);
    this.group.add(sprite);

    scene.add(this.group);
  }

  private createLabelSprite(text: string, color: number): THREE.Sprite {
    const canvas = document.createElement('canvas');
    canvas.width = 256;
    canvas.height = 64;
    const ctx = canvas.getContext('2d');
    if (ctx) {
      ctx.fillStyle = 'rgba(24, 24, 27, 0.85)';
      ctx.roundRect ? ctx.roundRect(8, 8, 240, 48, 8) : ctx.rect(8, 8, 240, 48);
      ctx.fill();
      ctx.strokeStyle = `rgba(${ (color >> 16) & 255 }, ${ (color >> 8) & 255 }, ${ color & 255 }, 0.6)`;
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.font = '600 20px "JetBrains Mono", monospace';
      ctx.fillStyle = '#ffffff';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(text, 128, 32);
    }

    const texture = new THREE.CanvasTexture(canvas);
    texture.minFilter = THREE.LinearFilter;
    const spriteMat = new THREE.SpriteMaterial({ map: texture, transparent: true });
    const sprite = new THREE.Sprite(spriteMat);
    sprite.scale.set(1.5, 0.38, 1);
    return sprite;
  }

  public update(time: number): void {
    const pulse = Math.sin(time * 2.5 + this.timeOffset) * 0.08;
    this.coreMesh.rotation.y += 0.008;
    this.coreMesh.rotation.x += 0.004;

    this.haloMesh.rotation.y -= 0.006;
    this.haloMesh.rotation.z += 0.005;

    const scale = this.baseScale + pulse;
    this.coreMesh.scale.set(scale / this.baseScale, scale / this.baseScale, scale / this.baseScale);
  }

  public destroy(scene: THREE.Scene): void {
    scene.remove(this.group);
    this.coreMesh.geometry.dispose();
    this.haloMesh.geometry.dispose();
  }
}
