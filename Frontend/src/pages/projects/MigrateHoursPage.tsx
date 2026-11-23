import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { ArrowLeft, ArrowRightLeft, Loader2, Plus, ShieldAlert } from 'lucide-react';
import { useAuth } from '@/contexts/AuthContext';
import { useProjects, useCreateProject } from '@/hooks/useProjects';
import { useActiveClients } from '@/hooks/useClients';
import { useProjectRosterForMigration, usePreviewHoursMigration, useApplyHoursMigration } from '@/hooks/useProjectHoursMigration';
import { MigrationPlan } from '@/types';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Checkbox } from '@/components/ui/checkbox';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { SearchableCombobox } from '@/components/ui/SearchableCombobox';
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';

export default function MigrateHoursPage() {
  const navigate = useNavigate();
  const { isAdmin } = useAuth();
  const { data: projects = [] } = useProjects();
  const { data: clients = [] } = useActiveClients();
  const createProject = useCreateProject();

  const [sourceProjectId, setSourceProjectId] = useState<string | null>(null);
  const [selectedUserIds, setSelectedUserIds] = useState<Set<string>>(new Set());
  const [targetProjectId, setTargetProjectId] = useState<string | null>(null);
  const [plan, setPlan] = useState<MigrationPlan | null>(null);

  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [newProjectName, setNewProjectName] = useState('');
  const [newProjectClientId, setNewProjectClientId] = useState('');
  const [isCreatingProject, setIsCreatingProject] = useState(false);

  const { data: roster = [], isLoading: rosterLoading } = useProjectRosterForMigration(sourceProjectId ?? undefined);
  const previewMigration = usePreviewHoursMigration();
  const applyMigration = useApplyHoursMigration();

  const clientNameById = useMemo(() => new Map(clients.map(c => [c.id, c.name])), [clients]);
  const projectOptions = useMemo(
    () => projects
      .sort((a, b) => a.name.localeCompare(b.name))
      .map(p => ({ id: p.id, label: p.name, sublabel: clientNameById.get(p.client_id) })),
    [projects, clientNameById],
  );
  const targetProjectOptions = useMemo(
    () => projectOptions.filter(p => p.id !== sourceProjectId),
    [projectOptions, sourceProjectId],
  );

  function resetAfterSourceChange(id: string | null) {
    setSourceProjectId(id);
    setSelectedUserIds(new Set());
    setPlan(null);
  }

  function toggleUser(userId: string) {
    setSelectedUserIds(prev => {
      const next = new Set(prev);
      if (next.has(userId)) next.delete(userId); else next.add(userId);
      return next;
    });
    setPlan(null);
  }

  async function handleCreateProject() {
    if (!newProjectName.trim()) { toast.error('Enter a project name.'); return; }
    if (!newProjectClientId) { toast.error('Select a client.'); return; }
    setIsCreatingProject(true);
    try {
      const project = await createProject.mutateAsync({ name: newProjectName.trim(), client_id: newProjectClientId });
      setTargetProjectId(project.id);
      setPlan(null);
      toast.success(`Project "${project.name}" created — finish setting it up from Projects when you have a moment.`);
      setIsCreateOpen(false);
      setNewProjectName('');
      setNewProjectClientId('');
    } catch {
      toast.error('Failed to create project.');
    } finally {
      setIsCreatingProject(false);
    }
  }

  const canPreview = !!sourceProjectId && !!targetProjectId && selectedUserIds.size > 0;

  async function handlePreview() {
    if (!canPreview) return;
    try {
      const result = await previewMigration.mutateAsync({
        source_project_id: sourceProjectId!, target_project_id: targetProjectId!, user_ids: [...selectedUserIds],
      });
      setPlan(result);
    } catch (e) {
      toast.error(e instanceof Error ? e.message.replace(/^API error \d+: /, '') : 'Failed to preview the migration.');
    }
  }

  async function handleApply() {
    if (!plan) return;
    if (!confirm(`Move ${plan.employees.length} ${plan.employees.length === 1 ? 'person\'s' : 'people\'s'} hours from "${plan.source_project_name}" to "${plan.target_project_name}"? This can't be undone from here.`)) return;
    try {
      const result = await applyMigration.mutateAsync({
        source_project_id: sourceProjectId!, target_project_id: targetProjectId!, user_ids: [...selectedUserIds],
      });
      setPlan(result);
      toast.success('Hours migrated.');
      setSelectedUserIds(new Set());
    } catch (e) {
      toast.error(e instanceof Error ? e.message.replace(/^API error \d+: /, '') : 'Failed to apply the migration.');
    }
  }

  if (!isAdmin) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" className="gap-2 -ml-2" onClick={() => navigate('/projects')}><ArrowLeft className="h-4 w-4" /> Projects</Button>
        <Card className="card-elevated">
          <CardContent className="flex flex-col items-center gap-2 py-16 text-muted-foreground">
            <ShieldAlert className="h-8 w-8" />
            <p>Admin access required — this moves hours that may already be invoiced.</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  const busy = previewMigration.isPending || applyMigration.isPending;

  return (
    <div className="space-y-6 pb-12">
      <div className="space-y-1">
        <Button variant="ghost" size="sm" className="gap-2 -ml-2 text-muted-foreground" onClick={() => navigate('/projects')}>
          <ArrowLeft className="h-4 w-4" /> Projects
        </Button>
        <h1 className="text-2xl font-bold text-foreground flex items-center gap-2"><ArrowRightLeft className="h-5 w-5" /> Migrate Hours</h1>
        <p className="text-muted-foreground">
          Move specific people's logged hours and Staffing assignment off a project they were wrongly put on, onto the
          correct one — everyone else on the source project is left untouched.
        </p>
      </div>

      <Card className="card-elevated">
        <CardHeader className="pb-3"><CardTitle className="text-base">1. Source project — where the hours currently are</CardTitle></CardHeader>
        <CardContent>
          <SearchableCombobox
            options={projectOptions}
            value={sourceProjectId}
            onChange={resetAfterSourceChange}
            placeholder="Select the project the hours were wrongly logged on..."
          />
        </CardContent>
      </Card>

      {sourceProjectId && (
        <Card className="card-elevated">
          <CardHeader className="pb-3">
            <CardTitle className="text-base">2. Who to migrate</CardTitle>
            <p className="text-xs text-muted-foreground">
              Anyone with logged hours and/or a Staffing assignment on the source project — not just the formally
              assigned ones.
            </p>
          </CardHeader>
          <CardContent>
            {rosterLoading ? (
              <div className="flex justify-center py-6"><Loader2 className="h-5 w-5 animate-spin text-primary" /></div>
            ) : roster.length === 0 ? (
              <p className="text-sm text-muted-foreground py-4 text-center">Nobody has hours or a Staffing assignment on this project.</p>
            ) : (
              <div className="space-y-1">
                {roster.map(m => (
                  <label key={m.user_id} className="flex items-center gap-3 rounded-md px-2 py-2 hover:bg-muted/50 cursor-pointer">
                    <Checkbox checked={selectedUserIds.has(m.user_id)} onCheckedChange={() => toggleUser(m.user_id)} />
                    <span className="flex-1 text-sm font-medium">{m.name}</span>
                    {m.is_assigned && <Badge variant="outline" className="text-xs">Assigned</Badge>}
                    <span className="text-xs text-muted-foreground tabular-nums w-16 text-right">{m.logged_hours.toFixed(1)}h</span>
                  </label>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {sourceProjectId && selectedUserIds.size > 0 && (
        <Card className="card-elevated">
          <CardHeader className="pb-3"><CardTitle className="text-base">3. Target project — where the hours should actually be</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <SearchableCombobox
              options={targetProjectOptions}
              value={targetProjectId}
              onChange={id => { setTargetProjectId(id); setPlan(null); }}
              placeholder="Select the correct project..."
            />
            <Button variant="outline" size="sm" className="gap-1.5" onClick={() => setIsCreateOpen(true)}>
              <Plus className="h-3.5 w-3.5" /> Or create a new project
            </Button>
          </CardContent>
        </Card>
      )}

      {canPreview && (
        <div className="flex justify-end">
          <Button variant="outline" className="gap-2" disabled={busy} onClick={handlePreview}>
            {previewMigration.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
            Preview Migration
          </Button>
        </div>
      )}

      {plan && (
        <Card className="card-elevated border-primary/30">
          <CardHeader className="pb-3">
            <CardTitle className="text-base">
              {plan.source_project_name} <ArrowRightLeft className="h-4 w-4 inline mx-1.5 text-muted-foreground" /> {plan.target_project_name}
            </CardTitle>
            {(plan.roles_created.length > 0 || plan.roles_reused.length > 0) && (
              <p className="text-xs text-muted-foreground">
                {plan.roles_created.length > 0 && `New role(s) on target: ${plan.roles_created.join(', ')}. `}
                {plan.roles_reused.length > 0 && `Reusing existing role(s): ${plan.roles_reused.join(', ')}.`}
              </p>
            )}
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="space-y-2">
              {plan.employees.map(e => (
                <div key={e.user_id} className="flex flex-wrap items-center gap-2 text-sm border-b pb-2 last:border-b-0 last:pb-0">
                  <span className="font-medium">{e.name}</span>
                  <span className="text-muted-foreground">— {e.entries_moved} entries moved</span>
                  {e.entries_discarded > 0 && (
                    <Badge variant="outline" className="text-xs text-amber-700 dark:text-amber-400 border-amber-300 dark:border-amber-800">
                      {e.entries_discarded} duplicate{e.entries_discarded === 1 ? '' : 's'} discarded
                    </Badge>
                  )}
                  {e.invoice_protected_duplicates > 0 && (
                    <Badge variant="outline" className="text-xs text-sky-700 dark:text-sky-400 border-sky-300 dark:border-sky-800">
                      {e.invoice_protected_duplicates} invoiced dup{e.invoice_protected_duplicates === 1 ? '' : 's'} kept
                    </Badge>
                  )}
                  {e.assignment_copied ? (
                    <Badge variant="outline" className="text-xs">Staffing assignment copied</Badge>
                  ) : e.assignment_skipped_reason ? (
                    <Badge variant="outline" className="text-xs text-muted-foreground">{e.assignment_skipped_reason}</Badge>
                  ) : null}
                </div>
              ))}
            </div>
            {plan.warnings.length > 0 && (
              <div className="rounded-md border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/40 p-3 space-y-1">
                {plan.warnings.map((w, i) => <p key={i} className="text-xs text-amber-800 dark:text-amber-300">{w}</p>)}
              </div>
            )}
            <div className="flex justify-end">
              <Button className="gap-2" disabled={busy} onClick={handleApply}>
                {applyMigration.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
                Confirm &amp; Migrate
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      <Dialog open={isCreateOpen} onOpenChange={setIsCreateOpen}>
        <DialogContent className="max-w-sm">
          <DialogHeader><DialogTitle>New Project</DialogTitle></DialogHeader>
          <div className="space-y-4 py-2">
            <div className="space-y-1.5">
              <Label>Project Name *</Label>
              <Input autoFocus value={newProjectName} onChange={e => setNewProjectName(e.target.value)} placeholder="e.g. Acme Corp — Phase 2" />
            </div>
            <div className="space-y-1.5">
              <Label>Client *</Label>
              <SearchableCombobox
                options={clients.map(c => ({ id: c.id, label: c.name }))}
                value={newProjectClientId || null}
                onChange={id => setNewProjectClientId(id ?? '')}
                placeholder="Select a client..."
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setIsCreateOpen(false)}>Cancel</Button>
            <Button onClick={handleCreateProject} disabled={isCreatingProject}>
              {isCreatingProject && <Loader2 className="h-4 w-4 mr-1.5 animate-spin" />}
              Create &amp; Use
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
