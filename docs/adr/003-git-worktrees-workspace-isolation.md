# ADR-003: Git Worktrees for Workspace Isolation

## Status
Accepted

## Context
The AI Gateway executes coding agents (Kilo CLI, future agents) on remote workers. Each job requires:
- Isolated filesystem workspace per job (no cross-job contamination)
- Git history access for the project repository
- Ability to create branches, commit changes, push results
- Path traversal prevention (jobs must not escape approved workspace)
- Fast workspace provisioning (< 5 seconds)
- Support for parallel jobs on the same project

## Decision
Use **Git worktrees** for per-job workspace isolation.

## Rationale
| Approach | Pros | Cons |
|----------|------|------|
| **Git worktrees (Chosen)** | Native Git, shares .git/objects (disk efficient), instant branch switching, proper Git history, supports concurrent branches | Requires Git on worker, main repo must be cloned first |
| Docker volumes + git clone | Complete isolation, no Git dependency on worker | Slow (full clone per job), high disk usage, no shared object store |
| Temporary directories + rsync | Simple, no Git on worker | No Git history, slow sync, manual branch management |
| Kubernetes pods | Strong isolation, cloud-native | Overkill for single VPS, complex networking |

Git worktrees provide the optimal balance: native Git semantics, disk efficiency (shared object database), instant provisioning (`git worktree add`), and proper branch isolation. Each job gets its own worktree directory with a unique branch.

## Consequences
### Positive
- **Disk efficient**: Shared `.git/objects` across all worktrees (~100MB vs 100MB × jobs)
- **Fast provisioning**: `git worktree add ../worktrees/job-{id} -b job/{id}` ~ 100ms
- **True Git isolation**: Each worktree has independent working tree, index, HEAD
- **Native branch workflow**: Job branch can be pushed, PR'd, merged upstream
- **Cleanup**: `git worktree remove` + `git branch -D` on job completion
- **Path validation**: Canonical paths easily enforced within worktree root

### Negative
- Requires Git installed on all workers
- Main repository must be pre-cloned on worker (during worker setup)
- Worktree limit: Git supports ~1000s worktrees, but practical limit lower
- Stale worktrees if job crashes (cleanup needed)
- Cannot worktree across different repositories (submodules need handling)

### Mitigations
- Worker Dockerfile includes Git
- Worker enrollment clones approved repositories during setup
- Gateway manages worktree lifecycle (create on job assign, cleanup on complete/fail/cancel)
- Background cleanup job removes stale worktrees (> 24h old, no active job)
- Submodules: initialize in main clone, worktrees inherit submodule config
- Path validation: `os.path.commonpath([worktree_root, requested_path]) == worktree_root`

## Workspace Model
```
Approved Workspace (registered in Gateway)
    │
    ├── Main Repository Clone (/opt/workspaces/{workspace_id}/repo)
    │       ├── .git/ (shared object database)
    │       ├── main branch
    │       └── submodules/
    │
    └── Job Worktrees (/opt/workspaces/{workspace_id}/worktrees/)
            ├── job-{uuid-1}/ (branch: job/{uuid-1})
            ├── job-{uuid-2}/ (branch: job/{uuid-2})
            └── ...
```

## Path Validation Rules
1. All file operations must resolve to canonical path within assigned worktree
2. Symlinks resolved and validated against worktree root
3. `..` traversal blocked at filesystem level (chroot-like via path prefix check)
4. Absolute paths rejected; all paths relative to worktree root
5. Submodule paths validated recursively

## Related Decisions
- ADR-013: Routing policy engine (worker selection includes workspace)
- TASK-OWU-310: Workspace registry + Git worktree management
- TASK-OWU-311: Path validation: canonical paths, traversal prevention
- TASK-OWU-404: Workspace enforcement (Git worktree per job)