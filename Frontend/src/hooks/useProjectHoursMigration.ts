import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { ProjectRosterMember, MigrationPlan } from '@/types';

/** Who to pick from when migrating hours OFF a project — anyone with logged
 * hours and/or a Staffing assignment on it, not just the formally assigned
 * ones. See Backend/routers/project_hours_migration.py. */
export function useProjectRosterForMigration(projectId?: string) {
  return useQuery({
    queryKey: ['project-hours-migration', 'roster', projectId],
    queryFn: () => api.get<ProjectRosterMember[]>(`/project-hours-migration/roster?project_id=${projectId}`),
    enabled: !!projectId,
  });
}

type MigrateBody = { source_project_id: string; target_project_id: string; user_ids: string[] };

/** Same plan apply() would commit, rolled back instead — shows exactly what
 * will happen before the admin confirms. */
export function usePreviewHoursMigration() {
  return useMutation({
    mutationFn: (body: MigrateBody) => api.post<MigrationPlan>('/project-hours-migration/preview', body),
  });
}

export function useApplyHoursMigration() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: MigrateBody) => api.post<MigrationPlan>('/project-hours-migration/apply', body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['projects'] });
      queryClient.invalidateQueries({ queryKey: ['staffing'] });
      queryClient.invalidateQueries({ queryKey: ['time-entries'] });
      queryClient.invalidateQueries({ queryKey: ['assigned-projects'] });
      queryClient.invalidateQueries({ queryKey: ['project-hours-migration'] });
    },
  });
}
