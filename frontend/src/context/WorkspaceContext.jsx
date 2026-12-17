import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { workspaceService } from '../services/workspaceService';
import { useAuth } from './AuthContext';

const WorkspaceContext = createContext(null);

export function WorkspaceProvider({ children }) {
  const { user } = useAuth();
  const [workspaces, setWorkspaces] = useState([]);
  const [selectedWorkspaceId, setSelectedWorkspaceId] = useState('');
  const [loadingWorkspaces, setLoadingWorkspaces] = useState(false);
  const [workspaceError, setWorkspaceError] = useState('');

  const refreshWorkspaces = useCallback(async () => {
    if (!user || user.role === 'Admin') {
      setWorkspaces([]);
      setSelectedWorkspaceId('');
      setWorkspaceError('');
      return [];
    }

    setLoadingWorkspaces(true);
    setWorkspaceError('');
    try {
      const list = await workspaceService.listWorkspaces();
      setWorkspaces(list);
      setSelectedWorkspaceId((prev) => {
        if (prev && list.some((w) => w.id === prev)) return prev;
        return list[0]?.id || '';
      });
      return list;
    } catch (err) {
      setWorkspaceError(err?.response?.data?.detail || 'Unable to load workspaces');
      return [];
    } finally {
      setLoadingWorkspaces(false);
    }
  }, [user]);

  useEffect(() => {
    refreshWorkspaces();
  }, [refreshWorkspaces]);

  const selectedWorkspace =
    workspaces.find((w) => w.id === selectedWorkspaceId) || null;

  return (
    <WorkspaceContext.Provider
      value={{
        workspaces,
        selectedWorkspaceId,
        setSelectedWorkspaceId,
        selectedWorkspace,
        loadingWorkspaces,
        workspaceError,
        refreshWorkspaces,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspaces() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error('useWorkspaces must be used inside WorkspaceProvider');
  return ctx;
}
