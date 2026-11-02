import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { TracePipelineScene } from './TracePipelineScene';

export interface Canvas3DProps {
  className?: string;
  initialMode?: 'zero-infra' | 'heavy-infra';
}

export const Canvas3D: React.FC<Canvas3DProps> = ({
  className = '',
  initialMode = 'zero-infra',
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const sceneInstanceRef = useRef<TracePipelineScene | null>(null);
  const [rendererType, setRendererType] = useState<'WebGPU' | 'WebGL 2' | 'WebGL 1' | 'Detecting...'>('Detecting...');
  const [mode, setMode] = useState<'zero-infra' | 'heavy-infra'>(initialMode);
  const [fps, setFps] = useState<number>(60);

  useEffect(() => {
    let isMounted = true;
    const container = containerRef.current;
    if (!container) return;

    async function initRenderer(): Promise<{ renderer: THREE.WebGLRenderer; type: 'WebGPU' | 'WebGL 2' | 'WebGL 1' }> {
      // 1. Attempt WebGPU initialization if available
      if (typeof navigator !== 'undefined' && 'gpu' in navigator && (navigator as any).gpu) {
        try {
          const adapter = await (navigator as any).gpu.requestAdapter();
          if (adapter) {
            // Dynamic import three/webgpu to prevent bundling failure in non-WebGPU environments
            const { WebGPURenderer } = await import('three/webgpu' as any);
            const webgpuRenderer = new (WebGPURenderer as any)({
              antialias: true,
              alpha: true,
              powerPreference: 'high-performance',
            });
            await webgpuRenderer.init();
            return { renderer: webgpuRenderer, type: 'WebGPU' };
          }
        } catch (err) {
          console.warn('[AgentLoupe 3D] WebGPU init failed, falling back to WebGL2:', err);
        }
      }

      // 2. WebGL 2 Fallback
      try {
        const canvas = document.createElement('canvas');
        const gl2 = canvas.getContext('webgl2');
        if (gl2) {
          const webgl2Renderer = new THREE.WebGLRenderer({
            antialias: true,
            alpha: true,
            powerPreference: 'high-performance',
          });
          return { renderer: webgl2Renderer, type: 'WebGL 2' };
        }
      } catch (err) {
        console.warn('[AgentLoupe 3D] WebGL2 init failed, falling back to WebGL1:', err);
      }

      // 3. WebGL 1 Fallback
      const fallbackRenderer = new THREE.WebGLRenderer({
        antialias: false,
        alpha: true,
      });
      return { renderer: fallbackRenderer, type: 'WebGL 1' };
    }

    initRenderer().then(({ renderer, type }) => {
      if (!isMounted || !container) return;

      setRendererType(type);
      renderer.setSize(container.clientWidth, container.clientHeight);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      container.appendChild(renderer.domElement);

      const sceneInstance = new TracePipelineScene(container, renderer, { mode });
      sceneInstanceRef.current = sceneInstance;

      // Simple FPS monitor
      let frameCount = 0;
      let lastTime = performance.now();
      const interval = setInterval(() => {
        const now = performance.now();
        const currentFps = Math.round((frameCount * 1000) / (now - lastTime));
        setFps(Math.min(currentFps || 60, 60));
        frameCount = 0;
        lastTime = now;
      }, 1000);

      const countFrame = () => {
        frameCount++;
        if (isMounted) requestAnimationFrame(countFrame);
      };
      requestAnimationFrame(countFrame);

      return () => {
        clearInterval(interval);
      };
    });

    return () => {
      isMounted = false;
      if (sceneInstanceRef.current) {
        sceneInstanceRef.current.destroy();
        sceneInstanceRef.current = null;
      }
      if (container) {
        while (container.firstChild) {
          container.removeChild(container.firstChild);
        }
      }
    };
  }, []);

  const handleToggleMode = (newMode: 'zero-infra' | 'heavy-infra') => {
    setMode(newMode);
    if (sceneInstanceRef.current) {
      sceneInstanceRef.current.setMode(newMode);
    }
  };

  return (
    <div className={`relative w-full h-full overflow-hidden rounded-2xl ${className}`}>
      {/* 3D WebGL / WebGPU Canvas Container */}
      <div ref={containerRef} className="absolute inset-0 w-full h-full" />

      {/* Floating Diagnostics & Engine Telemetry Pill */}
      <div className="absolute top-4 left-4 z-20 flex flex-wrap items-center gap-2 pointer-events-auto">
        <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-zinc-900/80 backdrop-blur-md border border-white/10 text-xs font-mono text-zinc-300 shadow-lg">
          <span className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse" />
          <span>Pipeline: <strong className="text-cyan-400">Live DAG</strong></span>
        </div>

        <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-zinc-900/80 backdrop-blur-md border border-white/10 text-xs font-mono text-zinc-300 shadow-lg">
          <span className="text-zinc-500">Engine:</span>
          <span className="font-semibold text-emerald-400">{rendererType}</span>
        </div>

        <div className="hidden sm:flex items-center gap-1 px-2.5 py-1 rounded-full bg-zinc-900/80 backdrop-blur-md border border-white/10 text-xs font-mono text-zinc-400">
          <span>{fps} FPS</span>
        </div>
      </div>

      {/* Interactive Metaphor Toggle: Zero-Infra vs Heavy Observability */}
      <div className="absolute bottom-4 right-4 z-20 pointer-events-auto">
        <div className="flex items-center p-1 rounded-xl bg-zinc-900/90 backdrop-blur-md border border-white/10 shadow-xl">
          <button
            type="button"
            onClick={() => handleToggleMode('zero-infra')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all duration-200 flex items-center gap-1.5 ${
              mode === 'zero-infra'
                ? 'bg-gradient-to-r from-cyan-500 to-emerald-500 text-black font-semibold shadow-md'
                : 'text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <span className="w-1.5 h-1.5 rounded-full bg-black/60" />
            AgentLoupe (Zero-Infra)
          </button>
          <button
            type="button"
            onClick={() => handleToggleMode('heavy-infra')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all duration-200 flex items-center gap-1.5 ${
              mode === 'heavy-infra'
                ? 'bg-rose-500/20 text-rose-400 border border-rose-500/40 font-semibold shadow-md'
                : 'text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <span>Heavy Infra (Docker + Cloud)</span>
          </button>
        </div>
      </div>

      {/* Decision Rationale Callout overlay */}
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 pointer-events-none mt-12 hidden md:block">
        <div className="px-3.5 py-2 rounded-xl bg-purple-950/40 backdrop-blur-md border border-purple-500/40 text-purple-200 text-xs font-mono shadow-2xl animate-bounce">
          <span className="text-purple-400">Router Rationale:</span> confidence &gt; 0.85 &rarr; execute_tool
        </div>
      </div>
    </div>
  );
};
export default Canvas3D;
