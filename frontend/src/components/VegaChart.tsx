import { useEffect, useRef, useState, useCallback } from 'react';
import embed, { Result, VisualizationSpec } from 'vega-embed';
import type { VegaLiteSpec } from '../types';
import { Download, Maximize2, X, ZoomIn, ZoomOut, RotateCcw } from 'lucide-react';

interface VegaChartProps {
  spec: VegaLiteSpec;
  title?: string;
  className?: string;
}

export function VegaChart({ spec, title, className = '' }: VegaChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [zoomLevel, setZoomLevel] = useState(1);

  // Add interactive selection to the spec for pan/zoom support
  const addInteractivity = useCallback((inputSpec: VegaLiteSpec): VegaLiteSpec => {
    const enhancedSpec = { ...inputSpec };

    // Add tooltip to mark if not present
    if (enhancedSpec.mark && typeof enhancedSpec.mark === 'object') {
      enhancedSpec.mark = {
        ...enhancedSpec.mark,
        tooltip: true,
      };
    } else if (enhancedSpec.mark && typeof enhancedSpec.mark === 'string') {
      enhancedSpec.mark = {
        type: enhancedSpec.mark,
        tooltip: true,
      };
    }

    // Add pan/zoom selection for scatter and line charts
    const chartType = typeof enhancedSpec.mark === 'object'
      ? enhancedSpec.mark.type
      : enhancedSpec.mark;

    if (['point', 'line', 'area', 'circle'].includes(chartType || '')) {
      // Add interval selection for pan/zoom
      enhancedSpec.params = [
        ...(enhancedSpec.params || []),
        {
          name: 'grid',
          select: {
            type: 'interval',
            resolve: 'global',
            translate: '[mousedown[!event.shiftKey], window:mouseup] > window:mousemove!',
            zoom: 'wheel![!event.ctrlKey]'
          },
          bind: 'scales'
        }
      ];
    }

    // Add hover highlight for all chart types
    if (!enhancedSpec.params?.some((p: { name: string }) => p.name === 'hover')) {
      enhancedSpec.params = [
        ...(enhancedSpec.params || []),
        {
          name: 'hover',
          select: {
            type: 'point',
            on: 'mouseover',
            clear: 'mouseout'
          }
        }
      ];
    }

    return enhancedSpec;
  }, []);

  useEffect(() => {
    if (!containerRef.current) return;

    const renderChart = async () => {
      try {
        setError(null);

        // Add interactivity to the spec
        const interactiveSpec = addInteractivity(spec);

        // Prepare the spec with defaults
        const fullSpec: VisualizationSpec = {
          $schema: 'https://vega.github.io/schema/vega-lite/v5.json',
          width: 'container' as const,
          height: 300,
          background: 'transparent',
          config: {
            view: { stroke: 'transparent' },
            axis: {
              labelColor: '#94a3b8',
              titleColor: '#e2e8f0',
              gridColor: '#334155',
              domainColor: '#475569',
            },
            legend: {
              labelColor: '#94a3b8',
              titleColor: '#e2e8f0',
            },
            title: {
              color: '#f1f5f9',
            },
          },
          ...interactiveSpec,
        } as VisualizationSpec;

        // Embed with enhanced options for interactivity
        const result = await embed(containerRef.current!, fullSpec, {
          actions: {
            export: true,
            source: false,
            compiled: false,
            editor: false,
          },
          theme: 'dark',
          renderer: 'canvas', // Canvas is better for interactivity
          tooltip: {
            theme: 'dark',
            sanitize: (value: unknown) => String(value),
          },
          hover: true,
        });

        // Store the view reference for programmatic control
        viewRef.current = result;

        // Add signal listeners for debugging/logging
        result.view.addSignalListener('hover', (_, value) => {
          // Could be used for custom hover behavior
          console.debug('Hover signal:', value);
        });

      } catch (err) {
        console.error('Vega embed error:', err);
        setError(err instanceof Error ? err.message : 'Failed to render chart');
      }
    };

    renderChart();

    // Cleanup
    return () => {
      if (viewRef.current) {
        viewRef.current.view.finalize();
        viewRef.current = null;
      }
    };
  }, [spec, addInteractivity]);

  // Zoom controls
  const handleZoomIn = useCallback(() => {
    if (viewRef.current) {
      const newZoom = Math.min(zoomLevel * 1.2, 5);
      setZoomLevel(newZoom);
      // Apply zoom transform via view
      viewRef.current.view.signal('zoom', newZoom).run();
    }
  }, [zoomLevel]);

  const handleZoomOut = useCallback(() => {
    if (viewRef.current) {
      const newZoom = Math.max(zoomLevel / 1.2, 0.2);
      setZoomLevel(newZoom);
      viewRef.current.view.signal('zoom', newZoom).run();
    }
  }, [zoomLevel]);

  const handleResetView = useCallback(() => {
    if (viewRef.current) {
      setZoomLevel(1);
      // Reset the view by re-running with original state
      viewRef.current.view.resize().run();
    }
  }, []);

  const handleDownload = async () => {
    if (!containerRef.current || !viewRef.current) return;

    try {
      // Export as PNG from canvas for better quality
      const imageURL = await viewRef.current.view.toImageURL('png', 2);
      const a = document.createElement('a');
      a.href = imageURL;
      a.download = `${title || 'chart'}.png`;
      a.click();
    } catch {
      // Fallback to SVG if PNG export fails
      const svg = containerRef.current.querySelector('svg');
      if (svg) {
        const svgData = new XMLSerializer().serializeToString(svg);
        const blob = new Blob([svgData], { type: 'image/svg+xml' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${title || 'chart'}.svg`;
        a.click();
        URL.revokeObjectURL(url);
      }
    }
  };

  if (error) {
    return (
      <div className={`bg-red-900/20 border border-red-800 rounded-lg p-4 ${className}`}>
        <p className="text-red-400 text-sm">Failed to render chart: {error}</p>
        <pre className="mt-2 text-xs text-gray-400 overflow-auto max-h-32">
          {JSON.stringify(spec, null, 2)}
        </pre>
      </div>
    );
  }

  const chartContent = (
    <div className={`relative group ${className}`}>
      {title && (
        <h4 className="text-sm font-medium text-gray-300 mb-2">{title}</h4>
      )}

      {/* Interactive instructions */}
      <div className="text-xs text-gray-500 mb-1 opacity-0 group-hover:opacity-100 transition-opacity">
        💡 Scroll to zoom • Drag to pan • Hover for details
      </div>

      <div
        ref={containerRef}
        className="w-full min-h-[300px] bg-dark-800/50 rounded-lg p-2 cursor-crosshair"
      />

      {/* Control buttons */}
      <div className="absolute top-2 right-2 flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
        <button
          onClick={handleZoomIn}
          className="p-1.5 bg-dark-700 rounded hover:bg-dark-600 transition-colors"
          title="Zoom In"
        >
          <ZoomIn size={14} className="text-gray-400" />
        </button>
        <button
          onClick={handleZoomOut}
          className="p-1.5 bg-dark-700 rounded hover:bg-dark-600 transition-colors"
          title="Zoom Out"
        >
          <ZoomOut size={14} className="text-gray-400" />
        </button>
        <button
          onClick={handleResetView}
          className="p-1.5 bg-dark-700 rounded hover:bg-dark-600 transition-colors"
          title="Reset View"
        >
          <RotateCcw size={14} className="text-gray-400" />
        </button>
        <div className="w-px bg-dark-600 mx-1" />
        <button
          onClick={handleDownload}
          className="p-1.5 bg-dark-700 rounded hover:bg-dark-600 transition-colors"
          title="Download PNG"
        >
          <Download size={14} className="text-gray-400" />
        </button>
        <button
          onClick={() => setIsFullscreen(!isFullscreen)}
          className="p-1.5 bg-dark-700 rounded hover:bg-dark-600 transition-colors"
          title="Fullscreen"
        >
          <Maximize2 size={14} className="text-gray-400" />
        </button>
      </div>

      {/* Zoom indicator */}
      {zoomLevel !== 1 && (
        <div className="absolute bottom-2 left-2 text-xs text-gray-500 bg-dark-800/80 px-2 py-1 rounded">
          {Math.round(zoomLevel * 100)}%
        </div>
      )}
    </div>
  );

  if (isFullscreen) {
    return (
      <div className="fixed inset-0 z-50 bg-dark-950/95 flex items-center justify-center p-8">
        <button
          onClick={() => setIsFullscreen(false)}
          className="absolute top-4 right-4 p-2 bg-dark-800 rounded-lg hover:bg-dark-700 transition-colors"
        >
          <X size={24} className="text-gray-400" />
        </button>
        <div className="w-full max-w-6xl">
          {chartContent}
        </div>
      </div>
    );
  }

  return chartContent;
}
