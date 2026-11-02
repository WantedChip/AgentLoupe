import * as THREE from 'three';
import { AgentNode3D, type NodeConfig } from './NodeMesh';
import { SplineFlow, type SplineEdgeData } from './SplineFlowParticles';
import { THEME_COLORS } from './TSLMaterials';

export interface SceneOptions {
  mode?: 'zero-infra' | 'heavy-infra';
  interactive?: boolean;
}

export class TracePipelineScene {
  public scene: THREE.Scene;
  public camera: THREE.PerspectiveCamera;
  public renderer: THREE.WebGLRenderer;
  private nodes: AgentNode3D[] = [];
  private splines: SplineFlow[] = [];
  private heavyInfraGroup: THREE.Group | null = null;
  private chipMesh: THREE.Mesh | null = null;
  private animFrameId: number | null = null;
  private targetRotation = { x: 0, y: 0 };
  private currentRotation = { x: 0, y: 0 };
  private clock = new THREE.Clock();
  private mode: 'zero-infra' | 'heavy-infra' = 'zero-infra';

  constructor(
    container: HTMLElement,
    rendererInstance: THREE.WebGLRenderer,
    options: SceneOptions = {}
  ) {
    this.renderer = rendererInstance;
    this.mode = options.mode ?? 'zero-infra';

    // Scene setup
    this.scene = new THREE.Scene();
    this.scene.fog = new THREE.FogExp2(THEME_COLORS.bg, 0.04);

    // Camera setup
    const aspect = container.clientWidth / container.clientHeight;
    this.camera = new THREE.PerspectiveCamera(50, aspect, 0.1, 100);
    this.camera.position.set(0.5, 0.8, 8.5);

    // Ambient and Directional Lighting
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.8);
    this.scene.add(ambientLight);

    const cyanLight = new THREE.PointLight(THEME_COLORS.cyanTelemetry, 3.5, 20);
    cyanLight.position.set(-3, 4, 3);
    this.scene.add(cyanLight);

    const purpleLight = new THREE.PointLight(THEME_COLORS.purpleDecision, 3.0, 20);
    purpleLight.position.set(1, -2, 2);
    this.scene.add(purpleLight);

    const emeraldLight = new THREE.PointLight(THEME_COLORS.emeraldTelemetry, 2.5, 20);
    emeraldLight.position.set(4, 3, 2);
    this.scene.add(emeraldLight);

    // Background Subtle Grid Floor
    const gridHelper = new THREE.GridHelper(30, 30, 0x27272a, 0x18181b);
    gridHelper.position.y = -2.5;
    this.scene.add(gridHelper);

    // Initialize Graph Topology
    this.buildMultiAgentGraph();
    this.buildModeArtifacts();

    // Event listeners
    if (options.interactive !== false) {
      window.addEventListener('mousemove', this.onMouseMove);
    }
    window.addEventListener('resize', this.onWindowResize);

    // Start loop
    this.animate();
  }

  private buildMultiAgentGraph(): void {
    const nodeConfigs: NodeConfig[] = [
      { id: 'input', label: 'User Intent', role: 'input', position: [-4.2, 0.6, 0] },
      { id: 'planner', label: 'Planner Agent', role: 'input', position: [-1.8, 1.4, -0.2] },
      { id: 'router', label: 'Decision Router', role: 'router', position: [0.6, 0.1, 0.4] },
      { id: 'mcp_code', label: 'MCP: Code Exec', role: 'tool', position: [3.4, 1.6, -0.6] },
      { id: 'mcp_search', label: 'MCP: Search', role: 'tool', position: [3.2, -1.2, 0.6] },
      { id: 'evaluator', label: 'Judge / Output', role: 'evaluator', position: [5.8, 0.4, 0] },
    ];

    for (const conf of nodeConfigs) {
      const node = new AgentNode3D(this.scene, conf);
      this.nodes.push(node);
    }

    const edgeConfigs: SplineEdgeData[] = [
      { start: [-4.2, 0.6, 0], end: [-1.8, 1.4, -0.2], color: THEME_COLORS.cyanTelemetry, curveHeight: 0.5, speed: 0.012 },
      { start: [-1.8, 1.4, -0.2], end: [0.6, 0.1, 0.4], color: THEME_COLORS.cyanTelemetry, curveHeight: 0.4, speed: 0.014 },
      // Conditional branching at router
      { start: [0.6, 0.1, 0.4], end: [3.4, 1.6, -0.6], color: THEME_COLORS.purpleDecision, curveHeight: 0.8, speed: 0.016 },
      { start: [0.6, 0.1, 0.4], end: [3.2, -1.2, 0.6], color: THEME_COLORS.purpleDecision, curveHeight: -0.6, speed: 0.01 },
      // Tool convergence into judge
      { start: [3.4, 1.6, -0.6], end: [5.8, 0.4, 0], color: THEME_COLORS.emeraldTelemetry, curveHeight: 0.4, speed: 0.015 },
      { start: [3.2, -1.2, 0.6], end: [5.8, 0.4, 0], color: THEME_COLORS.emeraldTelemetry, curveHeight: 0.5, speed: 0.012 },
    ];

    for (const edge of edgeConfigs) {
      const spline = new SplineFlow(this.scene, edge);
      this.splines.push(spline);
    }
  }

  private buildModeArtifacts(): void {
    // 1. Sleek Zero-Infra Glowing Chip (AgentLoupe mode)
    const chipGeo = new THREE.BoxGeometry(1.4, 0.2, 1.4);
    const chipMat = new THREE.MeshStandardMaterial({
      color: 0x18181b,
      emissive: new THREE.Color(THEME_COLORS.cyanTelemetry),
      emissiveIntensity: 0.9,
      roughness: 0.1,
      metalness: 0.9,
    });
    this.chipMesh = new THREE.Mesh(chipGeo, chipMat);
    this.chipMesh.position.set(0.6, -2.1, 0.4);
    this.scene.add(this.chipMesh);

    // 2. Heavy-Infra Group (Docker containers, server racks, cloud databases)
    this.heavyInfraGroup = new THREE.Group();
    const rackGeo = new THREE.BoxGeometry(0.7, 1.8, 0.7);
    const rackMat = new THREE.MeshStandardMaterial({
      color: 0x27272a,
      wireframe: true,
      roughness: 0.7,
    });

    const positions = [
      [-3.0, -1.5, -2],
      [-1.5, -1.5, -2],
      [0.0, -1.5, -2],
      [1.5, -1.5, -2],
      [3.0, -1.5, -2],
      [-2.0, -1.5, 2],
      [2.0, -1.5, 2],
    ];

    for (const pos of positions) {
      const rack = new THREE.Mesh(rackGeo, rackMat);
      rack.position.set(pos[0], pos[1], pos[2]);
      this.heavyInfraGroup.add(rack);
    }

    this.scene.add(this.heavyInfraGroup);
    this.setMode(this.mode);
  }

  public setMode(mode: 'zero-infra' | 'heavy-infra'): void {
    this.mode = mode;
    if (this.chipMesh && this.heavyInfraGroup) {
      if (mode === 'zero-infra') {
        this.chipMesh.visible = true;
        this.heavyInfraGroup.visible = false;
      } else {
        this.chipMesh.visible = false;
        this.heavyInfraGroup.visible = true;
      }
    }
  }

  private onMouseMove = (e: MouseEvent): void => {
    const x = (e.clientX / window.innerWidth) * 2 - 1;
    const y = -(e.clientY / window.innerHeight) * 2 + 1;
    this.targetRotation.y = x * 0.15;
    this.targetRotation.x = y * 0.1;
  };

  private onWindowResize = (): void => {
    const container = this.renderer.domElement.parentElement;
    if (!container) return;
    const width = container.clientWidth;
    const height = container.clientHeight;
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height);
  };

  private animate = (): void => {
    this.animFrameId = requestAnimationFrame(this.animate);

    const delta = this.clock.getDelta();
    const elapsedTime = this.clock.getElapsedTime();

    // Smooth camera inertia
    this.currentRotation.x += (this.targetRotation.x - this.currentRotation.x) * 0.05;
    this.currentRotation.y += (this.targetRotation.y - this.currentRotation.y) * 0.05;

    this.camera.position.x = 0.5 + this.currentRotation.y * 3;
    this.camera.position.y = 0.8 + this.currentRotation.x * 2;
    this.camera.lookAt(0.5, 0.4, 0);

    // Update nodes
    for (const node of this.nodes) {
      node.update(elapsedTime);
    }

    // Update particle flows
    for (const spline of this.splines) {
      spline.update(delta);
    }

    // Spin chip or heavy infra slightly
    if (this.chipMesh && this.chipMesh.visible) {
      this.chipMesh.rotation.y += 0.01;
    }
    if (this.heavyInfraGroup && this.heavyInfraGroup.visible) {
      this.heavyInfraGroup.rotation.y += 0.002;
    }

    this.renderer.render(this.scene, this.camera);
  };

  public destroy(): void {
    if (this.animFrameId !== null) {
      cancelAnimationFrame(this.animFrameId);
    }
    window.removeEventListener('mousemove', this.onMouseMove);
    window.removeEventListener('resize', this.onWindowResize);

    for (const node of this.nodes) {
      node.destroy(this.scene);
    }
    for (const spline of this.splines) {
      spline.destroy(this.scene);
    }
    this.renderer.dispose();
  }
}
