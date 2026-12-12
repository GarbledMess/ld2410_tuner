import { panelPresenceLanes } from "./panel/presence_lanes.js";
import { panelRendering } from "./panel/rendering.js";
import { panelComparison } from "./panel/comparison.js";
import { panelSources } from "./panel/sources.js";
import { panelTimingSettings } from "./panel/timing_settings.js";
import { panelBermuda } from "./panel/bermuda.js";
import { panelTimeoutSuggestion } from "./panel/timeout_suggestion.js";
import { panelBulkLabels } from "./panel/bulk_labels.js";
import { panelRecordedData } from "./panel/recorded_data.js";
import { panelStorage } from "./panel/storage.js";
import { panelJobs } from "./panel/jobs.js";
import { panelWorkers } from "./panel/workers.js";
import { panelSavedResults } from "./panel/saved_results.js";
import { panelHistoryGraph } from "./panel/history_graph.js";
import { panelTimeline } from "./panel/timeline.js";
import { panelZoom } from "./panel/zoom.js";
import { panelActivity } from "./panel/activity.js";
import { panelVisualization } from "./panel/visualization.js";
import { panelCards } from "./panel/card.js";
import { panelControls } from "./panel/controls.js";
import { panelLearning } from "./panel/learning.js";
import { panelChart } from "./panel/chart.js";
import { panelSelection } from "./panel/selection.js";
import { panelHistory } from "./panel/history.js";
import { panelRoomLearning } from "./panel/room_learning.js";
import { panelLayout, PlacementCollapse } from "./panel/layout.js";
import { panelRoomReport } from "./panel/room_report.js";
import { panelRoomTimeline } from "./panel/room_timeline.js";
import { panelRoomGraph } from "./panel/room_graph.js";
import { panelView } from "./panel/view.js";

// One distinct color per gate (0-8), shared between "move" and "still" views
// so a gate keeps its identity when you switch kind.

// Every disclosure starts closed; user choices survive snapshot updates.

class LD2410TunerPanel extends HTMLElement {
  constructor() {
    super();
    // Capture the version of this loaded entrypoint; polling must not relabel an old tab.
    this._frontendVersion = new URL(import.meta.url).searchParams.get("v");
    // Which cards are collapsed, keyed by placement ("<leaf id>|<device id>")
    // with a bare device id addressing every copy. Kept on the instance (not
    // recomputed in _draw) so a collapse/expand survives the periodic redraw
    // instead of springing back open every poll.
    this._collapsed = new PlacementCollapse();
    // Room tree node/leaf open state, keyed by node or leaf id.
    this._layoutOpen = new Map();
    this._radarEditorShown = new Set(); // Lone radars whose own editor was asked for.
    this._shownZones = new Set(); // Zones identical to their room that were asked for.
    // Group ids whose header (overview block) is open; headers start closed.
    this._groupOpen = new Set();
    // Device id -> placement last edited, so drafts come from that copy.
    this._lastEditedPlacement = new Map();
    // Devices we've already applied the "start collapsed" default to, so a
    // card the user deliberately expanded doesn't get re-collapsed under them.
    this._seenDevices = new Set();
    // `${deviceId}:${sectionKey}` -> collapsed boolean, for the subsections
    // nested inside an expanded card.
    this._sectionState = new Map();
    // Per-device chart UI state: selected gate/range, last fetched series,
    // loading/error flags, and any in-progress drag value.
    this._chartState = new Map();
    this._dragging = false;
    this._drafts = new Map();
    this._historyState = new Map();
    this._learningSelection = new Map();
    this._comparisonRequests = new Set();
    this._comparisonErrors = new Map();
    this._chartQueue = [];
    this._activeCharts = 0;
    this._activeActions = 0;
    this._busyCards = new Set();
    this._actionError = "";
    this._onVisibilityChange = () => {
      if (!document.hidden) this._load();
    };
  }

  set hass(hass) {
    this._hass = hass;
    if (!this.shadowRoot) this._render();
    if (!this._loaded) this._load();
    if (!this._pollTimer) {
      // Skip polling while the tab/panel isn't visible - no point hitting
      // the websocket every 3s for a view nobody's looking at - and catch
      // up immediately when it becomes visible again.
      this._pollTimer = setInterval(() => {
        if (!document.hidden) this._load();
      }, 3000);
      document.addEventListener("visibilitychange", this._onVisibilityChange);
    }
  }

  connectedCallback() {
    if (this._hass) {
      this.hass = this._hass;
      this._load(true);
    }
  }

  disconnectedCallback() {
    for (const state of this._roomCharts?.values() || []) {
      state.observer?.disconnect();
      state.element = null;
      state.request++;
      state.pendingKey = null;
    }
    for (const cs of this._chartState.values()) {
      cs.plotObserver?.disconnect();
      cs.plotObserver = null;
    }
    this._endDrag?.();
    if (this._pollTimer) clearInterval(this._pollTimer);
    this._pollTimer = null;
    document.removeEventListener("visibilitychange", this._onVisibilityChange);
  }

  // True while focus sits in a field the person is actively using (typing a
  // number, a native date/time picker that's open, or dragging a threshold
  // handle on a chart). Rebuilding the DOM underneath any of those is what
  // was closing date pickers, dropping keystrokes, and would just as easily
  // yank a chart's drag handle back mid-gesture, so a redraw during this
  // window is deferred rather than applied immediately.
  _isEditing() {
    if (this._dragging || this._activeActions) return true;
    const active = this.shadowRoot?.activeElement;
    if (
      !active ||
      active.matches('input[type="checkbox"], input[type="radio"]')
    )
      return false;
    return (
      Boolean(active.closest("[data-source-picker]")) ||
      ["INPUT", "SELECT", "TEXTAREA"].includes(active.tagName)
    );
  }

  async _export(id, format) {
    if (format === "csv") {
      const data = await this._call("export", { device_id: id });
      const name = String(id).replace(/[^A-Za-z0-9_.-]/g, "_"); // As the JSON export names it.
      this._download(this._csv(data), `ld2410-tuner-${name}.csv`, "text/csv");
      return;
    }
    // Weeks of day files are megabytes: the server writes the file, the browser downloads it.
    const { url, filename } = await this._call("export_file", {
      device_id: id,
    });
    await this._downloadLink(url, filename, "application/json");
  }

  async _downloadLink(url, filename, type) {
    const probe = new File([], filename, { type });
    if (navigator.share && navigator.canShare?.({ files: [probe] })) {
      // Sharing (mobile) hands over the file itself.
      const response = await fetch(url);
      if (!response.ok) throw new Error(`Download failed (${response.status})`);
      const file = new File([await response.blob()], filename, { type });
      navigator
        .share({ title: "LD2410 Tuner export", files: [file] })
        .catch(() => {});
      return;
    }
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
  }

  _download(content, filename, type) {
    const blob = new Blob([content], { type });
    const file = new File([blob], filename, { type });
    if (navigator.share && navigator.canShare?.({ files: [file] })) {
      navigator
        .share({ title: "LD2410 Tuner export", files: [file] })
        .catch(() => {});
      return;
    }
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  _csv(data) {
    const rows = [
      [
        "device",
        "gate",
        "kind",
        "present_samples",
        "not_present_samples",
        "present_p50",
        "present_p95",
        "present_p99",
        "present_max",
        "not_present_p50",
        "not_present_p95",
        "not_present_p99",
        "not_present_max",
        "current_threshold",
        "learned_threshold",
        "sensitivity",
        "specificity",
        "false_positive_rate",
        "false_negative_rate",
        "noise_floor_p99",
        "noise_ceiling",
        "safety_margin",
        "status",
        "auto_used",
        "auto_present_samples",
        "auto_not_present_samples",
      ],
    ];
    for (const d of Object.values(data.devices || {})) {
      for (let g = 0; g < 9; g++)
        for (const kind of ["move", "still"]) {
          const key = `g${g}_${kind}`,
            ps = d.histogram_stats?.[key]?.present || {},
            ns = d.histogram_stats?.[key]?.not_present || {};
          const p = d.last_learning?.proposals?.[key] || {};
          rows.push([
            d.name,
            `G${g}`,
            kind,
            ps.count || 0,
            ns.count || 0,
            ps.p50 ?? "",
            ps.p95 ?? "",
            ps.p99 ?? "",
            ps.max ?? "",
            ns.p50 ?? "",
            ns.p95 ?? "",
            ns.p99 ?? "",
            ns.max ?? "",
            d.current_thresholds?.[key] ?? "",
            p.threshold ?? "",
            p.sensitivity ?? "",
            p.specificity ?? "",
            p.false_positive_rate ?? "",
            p.false_negative_rate ?? "",
            p.noise_floor_p99 ?? "",
            p.noise_ceiling ?? "",
            p.safety_margin ?? "",
            p.status || "",
            p.auto_used ? "yes" : "no",
            p.auto_samples?.present ?? 0,
            p.auto_samples?.not_present ?? 0,
          ]);
        }
      rows.push(
        [],
        ["AUTO SEGMENTS", "state", "timestamp", "confidence", "score"],
      );
      for (const seg of d.auto_learning?.segments || []) {
        rows.push([
          d.name,
          seg.state,
          new Date(Number(seg.start) * 1000).toISOString(),
          seg.confidence ?? "",
          seg.score ?? "",
        ]);
      }
    }
    return rows
      .map((r) =>
        r.map((v) => `"${String(v ?? "").replaceAll('"', '""')}"`).join(","),
      )
      .join("\n");
  }

  // Two independently draggable handles mark a time range; a small toolbar
  // below the chart lets you cancel, or open a panel with editable
  // start/end fields (kept in sync with the handles both ways) and buttons
  // to commit PRESENT / NOT PRESENT / UNKNOWN for that range.
}
Object.assign(
  LD2410TunerPanel.prototype,
  panelRendering,
  panelComparison,
  panelTimingSettings,
  panelStorage,
  panelRecordedData,
  panelBermuda,
  panelTimeoutSuggestion,
  panelBulkLabels,
  panelSources,
  panelJobs,
  panelWorkers,
  panelSavedResults,
  panelHistoryGraph,
  panelTimeline,
  panelZoom,
  panelActivity,
  panelChart,
  panelPresenceLanes,
  panelVisualization,
  panelSelection,
  panelRoomLearning,
  panelLayout,
  panelRoomReport,
  panelRoomTimeline,
  panelRoomGraph,
  panelView,
  panelCards,
  panelControls,
  panelLearning,
  panelHistory,
);
customElements.define("ld2410-tuner-panel", LD2410TunerPanel);
