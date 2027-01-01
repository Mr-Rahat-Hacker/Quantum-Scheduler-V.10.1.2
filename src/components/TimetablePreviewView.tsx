import React, { useEffect, useMemo, useState } from 'react';
import { Download, GripVertical, AlertTriangle, XCircle, X, ArrowLeftRight, Palette } from 'lucide-react';
import { api } from '../api';
import type { MovePreviewResult, VersionDetail, VersionSummary } from '../types';
import {
  buildSubjectColorMap,
  colorPairForIndex,
  normalizeSubjectColorKey,
  type SubjectColorPair,
} from '../utils/subjectColors';
import { SolverDiagnosticsPanel } from './SolverDiagnosticsPanel';

interface TimetablePreviewViewProps {
  versions: VersionSummary[];
  selectedVersionId: number | null;
  onSelectVersion: (id: number) => void;
  isDemo?: boolean;
  notify: (msg: string, tone?: 'info' | 'success' | 'error') => void;
}

type ViewKind = 'course' | 'faculty' | 'lab';

interface CellData {
  assignmentId: number;
  title: string;
  subtitle: string;
  location: string;
  isLab: boolean;
  duration: number;
  isContinuation: boolean;
  colors: SubjectColorPair;
}

interface PendingMove {
  assignmentId: number;
  targetDay: number;
  targetSlot: number;
  check: MovePreviewResult;
}

export const TimetablePreviewView: React.FC<TimetablePreviewViewProps> = ({
  versions,
  selectedVersionId,
  onSelectVersion,
  isDemo = false,
  notify,
}) => {
  const [detail, setDetail] = useState<VersionDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [viewKind, setViewKind] = useState<ViewKind>('course');
  const [entityId, setEntityId] = useState<string>('');

  // Drag-and-drop + click-to-swap state
  const [draggedId, setDraggedId] = useState<number | null>(null);
  const [selectedMoveId, setSelectedMoveId] = useState<number | null>(null);
  const [hoverCellKey, setHoverCellKey] = useState<string | null>(null);
  const [checkingMove, setCheckingMove] = useState(false);
  const [pendingMove, setPendingMove] = useState<PendingMove | null>(null);
  const [applyingMove, setApplyingMove] = useState(false);
  const [showColorKey, setShowColorKey] = useState(false);

  const loadVersionDetail = async (targetId: number) => {
    setLoading(true);
    try {
      const d = await api.getVersion(targetId);
      setDetail(d);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to load timetable.', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const targetId = selectedVersionId ?? versions[0]?.id ?? null;
    if (!targetId) {
      setDetail(null);
      return;
    }
    if (selectedVersionId !== targetId) {
      onSelectVersion(targetId);
    }
    loadVersionDetail(targetId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedVersionId, versions.length]);

  useEffect(() => {
    setSelectedMoveId(null);
    setDraggedId(null);
  }, [viewKind, entityId, selectedVersionId]);

  const entityOptions = useMemo(() => {
    if (!detail) return [];
    if (viewKind === 'course') {
      return detail.entities.courses.map((c) => ({ id: c.course_id, label: c.course_name }));
    }
    if (viewKind === 'faculty') {
      return detail.entities.faculty.map((f) => ({ id: f.faculty_id, label: `${f.faculty_name} (${f.faculty_id})` }));
    }
    return detail.entities.labs.map((l) => ({ id: l.lab_id, label: `Lab ${l.lab_id}` }));
  }, [detail, viewKind]);

  useEffect(() => {
    if (entityOptions.length > 0 && !entityOptions.some((o) => o.id === entityId)) {
      setEntityId(entityOptions[0].id);
    }
  }, [entityOptions, entityId]);

  const subjectColorMap = useMemo(() => {
    if (!detail) return new Map<string, SubjectColorPair>();
    const subName = new Map(
      detail.entities.subjects.map((s) => [`${s.course_id}::${s.subject_id}`, s.subject_name])
    );
    const fallbackKeys = detail.assignments.map((a) =>
      normalizeSubjectColorKey(subName.get(`${a.course_id}::${a.subject_id}`), a.subject_id)
    );
    return buildSubjectColorMap(detail.entities.subjects, fallbackKeys);
  }, [detail]);

  const cellGrid = useMemo(() => {
    const map = new Map<string, CellData>();
    if (!detail || !entityId) return map;

    const courseName = new Map(detail.entities.courses.map((c) => [c.course_id, c.course_name]));
    const facName = new Map(detail.entities.faculty.map((f) => [f.faculty_id, f.faculty_name]));
    const subName = new Map(
      detail.entities.subjects.map((s) => [`${s.course_id}::${s.subject_id}`, s.subject_name])
    );

    for (const a of detail.assignments) {
      const match =
        (viewKind === 'course' && a.course_id === entityId) ||
        (viewKind === 'faculty' && a.faculty_id === entityId) ||
        (viewKind === 'lab' && a.session_type.includes('Lab') && a.location_id === entityId);
      if (!match) continue;

      const sName = subName.get(`${a.course_id}::${a.subject_id}`) || a.subject_id;
      const isLab = a.session_type.includes('Lab');
      const colorKey = normalizeSubjectColorKey(sName, a.subject_id);
      const colors = subjectColorMap.get(colorKey) ?? colorPairForIndex(0);
      for (let off = 0; off < a.duration; off++) {
        map.set(`${a.slot_index + off}::${a.day_index}`, {
          assignmentId: a.id,
          title: sName,
          subtitle:
            viewKind === 'course'
              ? facName.get(a.faculty_id) || a.faculty_id
              : viewKind === 'faculty'
                ? courseName.get(a.course_id) || a.course_id
                : `${courseName.get(a.course_id) || a.course_id} · ${facName.get(a.faculty_id) || a.faculty_id}`,
          location: viewKind === 'lab' ? '[Lab]' : `@${a.location_id} [${isLab ? 'Lab' : 'Lecture'}]`,
          isLab,
          duration: a.duration,
          isContinuation: off > 0,
          colors,
        });
      }
    }
    return map;
  }, [detail, viewKind, entityId, subjectColorMap]);

  const activeSubjectLegend = useMemo(() => {
    const seen = new Map<string, SubjectColorPair>();
    for (const cell of cellGrid.values()) {
      if (!seen.has(cell.title)) {
        seen.set(cell.title, cell.colors);
      }
    }
    return Array.from(seen.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  }, [cellGrid]);

  const executeMove = async (assignmentId: number, targetDay: number, targetSlot: number, force: boolean) => {
    if (!detail) return;
    setApplyingMove(true);
    try {
      const res = await api.applyMove(detail.id, {
        assignment_id: assignmentId,
        target_day: targetDay,
        target_slot: targetSlot,
        view_kind: viewKind,
        entity_id: entityId,
        force,
      });
      await loadVersionDetail(detail.id);
      setPendingMove(null);
      setSelectedMoveId(null);
      notify(
        res.check.action === 'swap'
          ? `Swapped classes cleanly at ${res.check.target_slot_label}.`
          : `Moved class to ${res.check.target_slot_label}.`,
        'success'
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not apply move.', 'error');
    } finally {
      setApplyingMove(false);
    }
  };

  const handleDropTarget = async (assignmentId: number, targetDay: number, targetSlot: number) => {
    if (!detail || checkingMove) return;
    setCheckingMove(true);
    setHoverCellKey(null);
    setDraggedId(null);
    try {
      const check = await api.previewMove(detail.id, {
        assignment_id: assignmentId,
        target_day: targetDay,
        target_slot: targetSlot,
        view_kind: viewKind,
        entity_id: entityId,
      });
      if (check.action === 'noop') {
        setSelectedMoveId(null);
        return;
      }
      // Show conflict popup whenever there is ANY hard clash OR soft warning
      if (!check.can_apply || check.warnings.length > 0) {
        setPendingMove({ assignmentId, targetDay, targetSlot, check });
      } else {
        await executeMove(assignmentId, targetDay, targetSlot, false);
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Clash check failed.', 'error');
    } finally {
      setCheckingMove(false);
    }
  };

  const handleCellClick = (dayIdx: number, slotIdx: number, cell?: CellData) => {
    if (selectedMoveId === null) {
      if (cell) setSelectedMoveId(cell.assignmentId);
      return;
    }
    if (cell && cell.assignmentId === selectedMoveId) {
      setSelectedMoveId(null);
      return;
    }
    handleDropTarget(selectedMoveId, dayIdx, slotIdx);
  };

  const activeEntityLabel = useMemo(() => {
    const found = entityOptions.find((o) => o.id === entityId);
    return found?.label ?? entityId;
  }, [entityOptions, entityId]);

  const activeEntityTag = viewKind === 'course' ? 'Batch' : viewKind === 'faculty' ? 'Faculty' : 'Lab';

  if (versions.length === 0) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-10 text-center space-y-2">
        <h2 className="text-lg font-semibold text-slate-900">No Generated Timetables Yet</h2>
        <p className="text-sm text-slate-500">
          Run the Generator to create a clash-free schedule, adjust it with drag-and-drop, and export styled Excel files.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-2.5">
      {/* Compact Single-Row ERP Toolbar */}
      <div className="bg-white border border-slate-200 rounded-lg px-2.5 py-2 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <div className="flex items-center gap-0.5 p-0.5 bg-slate-100 rounded-md shrink-0">
            {([
              { id: 'course', label: 'Courses' },
              { id: 'faculty', label: 'Faculty' },
              { id: 'lab', label: 'Labs' },
            ] as const).map((k) => (
              <button
                key={k.id}
                type="button"
                onClick={() => setViewKind(k.id)}
                className={`px-2.5 py-1 text-[11px] font-semibold rounded transition-colors cursor-pointer ${
                  viewKind === k.id ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {k.label}
              </button>
            ))}
          </div>

          <select
            value={detail?.id ?? ''}
            onChange={(e) => onSelectVersion(Number(e.target.value))}
            aria-label="Timetable Version"
            className="px-2 py-1 text-[11px] font-medium bg-white border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-indigo-500 max-w-[200px]"
          >
            {versions.map((v) => (
              <option key={v.id} value={v.id}>
                #{v.id} · {v.label} ({v.status})
              </option>
            ))}
          </select>

          <select
            value={entityId}
            onChange={(e) => setEntityId(e.target.value)}
            aria-label={`Select ${activeEntityTag}`}
            className="px-2 py-1 text-[11px] font-semibold text-slate-900 bg-white border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-indigo-500 max-w-[230px]"
          >
            {entityOptions.map((o) => (
              <option key={o.id} value={o.id}>
                {o.label}
              </option>
            ))}
          </select>

          {selectedMoveId !== null && (
            <button
              type="button"
              onClick={() => setSelectedMoveId(null)}
              className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-semibold text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-md cursor-pointer"
            >
              <ArrowLeftRight className="w-3 h-3" />
              <span>Pick target · Cancel</span>
            </button>
          )}
        </div>

        {detail && (
          <div className="flex flex-wrap items-center gap-1.5 shrink-0">
            {(['course', 'faculty', 'lab'] as const).map((kind) => (
              <a
                key={kind}
                href={api.exportExcelUrl(detail.id, kind)}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold text-white bg-indigo-600 rounded-md hover:bg-indigo-700 whitespace-nowrap"
              >
                <Download className="w-3 h-3" />
                <span>
                  {isDemo ? 'DEMO · ' : ''}
                  {kind === 'course' ? 'Course .xlsx' : kind === 'faculty' ? 'Faculty .xlsx' : 'Lab .xlsx'}
                </span>
              </a>
            ))}
          </div>
        )}
      </div>

      {/* Color-Coded Single-Screen Weekly Grid */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        {/* Slim Batch Title + Legend Strip */}
        <div className="px-2.5 py-1.5 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 shrink-0">
              {activeEntityTag}:
            </span>
            <h2 className="text-xs font-bold text-slate-900 truncate">
              {activeEntityLabel || 'Timetable'}
            </h2>
            {isDemo && (
              <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-200 shrink-0">
                DEMO
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3 text-[10px] text-slate-600 shrink-0">
            <span className="inline-flex items-center gap-1" title="Each subject gets its own color">
              <span className="w-2.5 h-2.5 rounded-xs bg-[#94BFEB] border border-[#2B6BAB]/40" />
              Lecture (deeper)
            </span>
            <span className="inline-flex items-center gap-1" title="Matching lighter shade of the same subject color">
              <span className="w-2.5 h-2.5 rounded-xs bg-[#D8E8F8] border border-slate-300 border-l-2 border-l-[#2B6BAB]" />
              Lab (lighter match)
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-xs bg-[#FFFF00] border border-slate-300" />
              Break
            </span>
            {activeSubjectLegend.length > 0 && (
              <button
                type="button"
                onClick={() => setShowColorKey((prev) => !prev)}
                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded border border-slate-300 bg-white text-slate-700 hover:bg-slate-100 font-semibold cursor-pointer"
              >
                <Palette className="w-2.5 h-2.5" />
                <span>Colors ({activeSubjectLegend.length})</span>
              </button>
            )}
          </div>
        </div>

        {showColorKey && activeSubjectLegend.length > 0 && (
          <div className="px-2.5 py-1.5 bg-white border-b border-slate-200 flex flex-wrap gap-1.5">
            {activeSubjectLegend.map(([name, c]) => (
              <span
                key={name}
                className="inline-flex items-center gap-1.5 px-1.5 py-0.5 rounded border border-slate-200 bg-slate-50 text-[10px] text-slate-800"
              >
                <span className="inline-flex items-center">
                  <span
                    className="w-2.5 h-2.5 rounded-l-xs border border-slate-300"
                    style={{ backgroundColor: c.lecture }}
                    title="Lecture color"
                  />
                  <span
                    className="w-2.5 h-2.5 rounded-r-xs border border-l-0 border-slate-300"
                    style={{ backgroundColor: c.lab }}
                    title="Lab color (lighter match)"
                  />
                </span>
                <span className="font-medium truncate max-w-[160px]">{name}</span>
              </span>
            ))}
          </div>
        )}

        {loading || !detail ? (
          <div className="h-72 animate-pulse bg-slate-50" />
        ) : (
          <div className="w-full overflow-x-auto lg:overflow-x-visible">
            <table className="w-full table-fixed border-collapse text-[10.5px]">
              <thead>
                <tr className="bg-[#E800A3] text-white">
                  <th
                    title={activeEntityLabel}
                    className="border border-slate-300 px-1.5 py-1.5 text-center font-bold w-[118px] leading-tight break-words"
                  >
                    {isDemo && (
                      <div className="text-[8.5px] font-bold tracking-wider uppercase text-white/90">
                        DEMO
                      </div>
                    )}
                    <div className="text-[10.5px] leading-tight">{activeEntityLabel || 'Time'}</div>
                  </th>
                  {detail.active_days.map((day) => (
                    <th
                      key={day}
                      className="border border-slate-300 px-1 py-1.5 text-center font-semibold text-[11px] truncate"
                    >
                      {day}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {detail.timeline.map((row, rIdx) => {
                  if (row.kind === 'break') {
                    return (
                      <tr key={`br-${rIdx}`}>
                        <td className="border border-slate-300 px-1 py-1 text-center font-mono text-[9.5px] font-semibold text-slate-900 bg-slate-50 leading-tight break-words">
                          {row.label}
                        </td>
                        {detail.active_days.map((d) => (
                          <td
                            key={d}
                            className="border border-slate-300 px-1 py-1 text-center text-[10px] font-semibold text-slate-900 bg-[#FFFF00]"
                          >
                            {row.name || 'Break'}
                          </td>
                        ))}
                      </tr>
                    );
                  }
                  const sIdx = row.slot_index ?? 0;
                  return (
                    <tr key={`sl-${sIdx}`}>
                      <td className="border border-slate-300 px-1 py-1 text-center font-mono text-[9.5px] font-semibold text-slate-900 bg-slate-50 leading-tight break-words">
                        {row.label}
                      </td>
                      {detail.active_days.map((day, dIdx) => {
                        const cellKey = `${sIdx}::${dIdx}`;
                        const cell = cellGrid.get(cellKey);
                        const isHovered = hoverCellKey === cellKey;
                        const isSelected = cell && cell.assignmentId === selectedMoveId;

                        return (
                          <td
                            key={day}
                            draggable={Boolean(cell)}
                            onDragStart={(e) => {
                              if (!cell) return;
                              setDraggedId(cell.assignmentId);
                              e.dataTransfer.setData('text/plain', String(cell.assignmentId));
                              e.dataTransfer.effectAllowed = 'move';
                            }}
                            onDragEnd={() => {
                              setDraggedId(null);
                              setHoverCellKey(null);
                            }}
                            onDragOver={(e) => {
                              e.preventDefault();
                              e.dataTransfer.dropEffect = 'move';
                              if (hoverCellKey !== cellKey) setHoverCellKey(cellKey);
                            }}
                            onDragLeave={() => {
                              if (hoverCellKey === cellKey) setHoverCellKey(null);
                            }}
                            onDrop={(e) => {
                              e.preventDefault();
                              const idRaw = e.dataTransfer.getData('text/plain');
                              const id = Number(idRaw || draggedId);
                              if (Number.isFinite(id) && id > 0) {
                                handleDropTarget(id, dIdx, sIdx);
                              }
                            }}
                            onClick={() => handleCellClick(dIdx, sIdx, cell)}
                            style={
                              cell
                                ? {
                                    backgroundColor: cell.isLab ? cell.colors.lab : cell.colors.lecture,
                                    borderLeftColor: cell.isLab ? cell.colors.accent : undefined,
                                    borderLeftWidth: cell.isLab ? '3px' : undefined,
                                  }
                                : undefined
                            }
                            className={`border border-slate-300 px-1 py-1 h-[50px] text-center align-middle leading-[1.15] text-slate-900 select-none transition-colors ${
                              !cell
                                ? 'bg-white text-slate-300 hover:bg-indigo-50/40 cursor-pointer'
                                : 'cursor-grab active:cursor-grabbing hover:brightness-95'
                            } ${isHovered ? 'ring-2 ring-inset ring-indigo-600' : ''} ${
                              isSelected ? 'ring-2 ring-inset ring-slate-900' : ''
                            }`}
                          >
                            {!cell ? (
                              <span className="text-[10px]">{selectedMoveId !== null ? 'Move here' : '—'}</span>
                            ) : (
                              <div className="relative overflow-hidden">
                                <GripVertical className="w-2.5 h-2.5 text-slate-700/50 absolute top-0 left-0 pointer-events-none" />
                                <p className="text-[10.5px] font-semibold break-words px-1">{cell.title}</p>
                                <p className="text-[9.5px] text-slate-800 break-words">{cell.subtitle}</p>
                                <p className="text-[9px] font-mono text-slate-700 break-words">
                                  {cell.location}
                                  {cell.duration === 2 ? ' (2h)' : ''}
                                </p>
                              </div>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {detail && <SolverDiagnosticsPanel metrics={detail.metrics} />}

      {/* Conflict / Warning Popup Modal */}
      {pendingMove && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white border border-slate-200 rounded-xl w-full max-w-lg overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                {pendingMove.check.hard_conflicts.length > 0 ? (
                  <XCircle className="w-5 h-5 text-red-600 shrink-0" />
                ) : (
                  <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0" />
                )}
                <h3 className="text-base font-semibold text-slate-900">
                  {pendingMove.check.hard_conflicts.length > 0
                    ? 'Schedule Conflict Detected'
                    : 'Scheduling Warning'}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setPendingMove(null)}
                className="p-1 text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 space-y-4 text-sm">
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1 text-slate-700">
                <p>
                  <span className="font-semibold text-slate-900">
                    {pendingMove.check.action === 'swap' ? 'Swapping:' : 'Moving:'}
                  </span>{' '}
                  {pendingMove.check.source_summary}
                </p>
                {pendingMove.check.target_summary && (
                  <p>
                    <span className="font-semibold text-slate-900">With:</span> {pendingMove.check.target_summary}
                  </p>
                )}
                <p>
                  <span className="font-semibold text-slate-900">Target Slot:</span>{' '}
                  {pendingMove.check.target_slot_label}
                </p>
              </div>

              {pendingMove.check.hard_conflicts.length > 0 && (
                <div className="space-y-1.5">
                  <p className="text-xs font-semibold text-red-700">
                    Hard Conflicts ({pendingMove.check.hard_conflicts.length})
                  </p>
                  <ul className="space-y-1.5 max-h-44 overflow-y-auto pr-1">
                    {pendingMove.check.hard_conflicts.map((msg, i) => (
                      <li key={i} className="text-xs text-red-800 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
                        {msg}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {pendingMove.check.warnings.length > 0 && (
                <div className="space-y-1.5">
                  <p className="text-xs font-semibold text-amber-800">
                    Warnings ({pendingMove.check.warnings.length})
                  </p>
                  <ul className="space-y-1.5 max-h-36 overflow-y-auto pr-1">
                    {pendingMove.check.warnings.map((msg, i) => (
                      <li key={i} className="text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                        {msg}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            <div className="px-6 py-4 border-t border-slate-200 bg-slate-50 flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setPendingMove(null)}
                className="px-4 py-2 text-xs font-semibold text-slate-700 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 cursor-pointer"
              >
                Cancel & Keep Original
              </button>
              <button
                type="button"
                disabled={applyingMove}
                onClick={() =>
                  executeMove(
                    pendingMove.assignmentId,
                    pendingMove.targetDay,
                    pendingMove.targetSlot,
                    pendingMove.check.hard_conflicts.length > 0
                  )
                }
                className={`px-4 py-2 text-xs font-semibold text-white rounded-lg disabled:opacity-60 cursor-pointer ${
                  pendingMove.check.hard_conflicts.length > 0
                    ? 'bg-red-600 hover:bg-red-700'
                    : 'bg-amber-600 hover:bg-amber-700'
                }`}
              >
                {applyingMove
                  ? 'Saving...'
                  : pendingMove.check.hard_conflicts.length > 0
                    ? 'Force Override Anyway'
                    : 'Confirm Move / Swap'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
