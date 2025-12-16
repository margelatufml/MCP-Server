import { useState, useEffect } from 'react';
import { Activity, AlertCircle, CheckCircle2, RefreshCw, ExternalLink } from 'lucide-react';
import { api } from '../services/api';
import type { HealthStatus } from '../types';

export function Header() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isChecking, setIsChecking] = useState(false);

  const checkHealth = async () => {
    setIsChecking(true);
    setError(null);
    try {
      const status = await api.healthCheck();
      setHealth(status);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Connection failed');
      setHealth(null);
    } finally {
      setIsChecking(false);
    }
  };

  useEffect(() => {
    checkHealth();
    const interval = setInterval(checkHealth, 30000);
    return () => clearInterval(interval);
  }, []);

  const isHealthy = health?.status === 'healthy';

  return (
    <header className="h-14 bg-dark-900 border-b border-dark-700 flex items-center justify-between px-4">
      <div className="flex items-center gap-3">
        <h2 className="text-lg font-medium text-white">Data Scientist Helper</h2>
        <span className="text-xs text-gray-500 bg-dark-800 px-2 py-1 rounded">
          v{health?.version || '1.0.0'}
        </span>
      </div>

      <div className="flex items-center gap-4">
        {/* Status indicator */}
        <div className="flex items-center gap-2">
          {isChecking ? (
            <RefreshCw size={16} className="text-gray-400 animate-spin" />
          ) : isHealthy ? (
            <CheckCircle2 size={16} className="text-green-400" />
          ) : (
            <AlertCircle size={16} className="text-red-400" />
          )}
          <span className={`text-sm ${isHealthy ? 'text-green-400' : 'text-red-400'}`}>
            {isHealthy ? 'Connected' : error || 'Disconnected'}
          </span>
        </div>

        {/* Service status */}
        {health && (
          <div className="hidden md:flex items-center gap-3 text-xs">
            <ServiceStatus name="Agent" status="running" />
            <ServiceStatus
              name="Vega"
              status={health.services.mcp_vegalite?.includes('8001') ? 'running' : 'stopped'}
            />
            <ServiceStatus
              name="Python"
              status={health.services.mcp_python_executor?.includes('8002') ? 'running' : 'stopped'}
            />
            <ServiceStatus
              name="Pipeline"
              status={health.services.mcp_pipeline?.includes('8003') ? 'running' : 'stopped'}
            />
          </div>
        )}

        {/* Langfuse link */}
        <a
          href="http://localhost:3001"
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-1 text-sm text-gray-400 hover:text-primary-400 transition-colors"
          title="Open Langfuse Dashboard"
        >
          <Activity size={16} />
          <span className="hidden sm:inline">Langfuse</span>
          <ExternalLink size={12} />
        </a>

        {/* Refresh button */}
        <button
          onClick={checkHealth}
          disabled={isChecking}
          className="p-2 hover:bg-dark-800 rounded-lg transition-colors"
          title="Refresh status"
        >
          <RefreshCw size={16} className={`text-gray-400 ${isChecking ? 'animate-spin' : ''}`} />
        </button>
      </div>
    </header>
  );
}

function ServiceStatus({ name, status }: { name: string; status: string }) {
  const isRunning = status === 'running';
  return (
    <div className="flex items-center gap-1">
      <div className={`w-1.5 h-1.5 rounded-full ${isRunning ? 'bg-green-400' : 'bg-red-400'}`} />
      <span className="text-gray-400">{name}</span>
    </div>
  );
}
