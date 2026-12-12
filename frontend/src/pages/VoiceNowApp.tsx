import { useState, useRef, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import {
  Mic,
  Upload,
  Lock,
  Settings,
  AlertTriangle,
  Layers,
  Zap,
  FileAudio,
  Shield,
  RotateCcw,
  Trash2,
  CheckCircle2,
  Clock,
  Headphones,
} from "lucide-react";
import { toast } from "sonner";

interface Buyer {
  ref: string;
  name: string;
  stripe_customer_id: string;
}

interface Job {
  id: string;
  filename: string;
  minutes: number;
  project: string;
  status: string;
  batch_id: string | null;
  completed_at: string | null;
}

/* ------------------------------------------------------------------ */
/*  VoiceNow – standalone speech-to-text SaaS UI                      */
/* ------------------------------------------------------------------ */
export default function VoiceNowApp() {
  const qc = useQueryClient();
  const [buyerRef, setBuyerRef] = useState("acme");
  const [minutes, setMinutes] = useState(5);
  const [project, setProject] = useState("support-assist");
  const [filename, setFilename] = useState("");
  const [batchCount, setBatchCount] = useState(400);
  const [batchMinutes, setBatchMinutes] = useState(5);
  const [batchId, setBatchId] = useState("b_0417");
  const [showAdmin, setShowAdmin] = useState(false);
  const [tamperSeal, setTamperSeal] = useState("");
  const [tamperMin, setTamperMin] = useState(50);
  const [retryBatch, setRetryBatch] = useState("");
  const [isDragging, setIsDragging] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const { data: buyers = [] } = useQuery<Buyer[]>({
    queryKey: ["vn-buyers"],
    queryFn: () => apiFetch("/api/voicenow/buyers"),
  });

  const { data: jobs = [] } = useQuery<Job[]>({
    queryKey: ["vn-jobs", buyerRef],
    queryFn: () =>
      apiFetch(`/api/voicenow/jobs?buyer_ref=${buyerRef}&limit=20`),
    refetchInterval: 2000,
  });

  // Auto-populate tamper seal from latest completed job
  const latestSealId =
    jobs.length > 0
      ? `seal_${buyerRef}_${String(jobs.length).padStart(6, "0")}`
      : "";
  const effectiveTamperSeal = tamperSeal || latestSealId;

  const runJob = useMutation({
    mutationFn: () =>
      apiFetch("/api/voicenow/jobs", {
        method: "POST",
        body: JSON.stringify({
          buyer_ref: buyerRef,
          minutes,
          project,
          filename: filename || "recording.mp3",
        }),
      }),
    onSuccess: (data: any) => {
      qc.invalidateQueries({ queryKey: ["vn-jobs"] });
      toast.success(`Job sealed: ${data?.seal_id ?? "done"}`);
      // Auto-populate retry field with the seal_id (forward is fwd_{seal_id})
      if (data?.seal_id) setRetryBatch(data.seal_id);
    },
    onError: (e: any) => toast.error(`Job failed: ${e.message || e}`),
  });

  const runBatch = useMutation({
    mutationFn: () =>
      apiFetch("/api/voicenow/batches", {
        method: "POST",
        body: JSON.stringify({
          buyer_ref: buyerRef,
          count: batchCount,
          minutes: batchMinutes,
          project,
          batch_id: batchId,
          api_key_id: "key_a91",
          ip: "203.0.113.24",
        }),
      }),
    onSuccess: (data: any) => {
      qc.invalidateQueries({ queryKey: ["vn-jobs"] });
      toast.success(`Batch done: ${data?.seal_count ?? 0} seals`);
      // Auto-populate retry field with the batch_id (forward is fwd_{batch_id})
      if (data?.batch_id) setRetryBatch(data.batch_id);
    },
    onError: (e: any) => toast.error(`Batch failed: ${e.message || e}`),
  });

  const retryBug = useMutation({
    mutationFn: () =>
      apiFetch("/api/voicenow/admin/retry-bug", {
        method: "POST",
        body: JSON.stringify({ batch_id: retryBatch }),
      }),
    onSuccess: () => toast.success("Retry bug fired"),
    onError: (e: any) => toast.error(`Retry bug failed: ${e.message || e}`),
  });

  const tamper = useMutation({
    mutationFn: () =>
      apiFetch("/api/voicenow/admin/tamper", {
        method: "POST",
        body: JSON.stringify({
          seal_id: effectiveTamperSeal,
          minutes: tamperMin,
        }),
      }),
    onSuccess: () =>
      toast.success(`Seal ${effectiveTamperSeal} tampered (${tamperMin} min)`),
    onError: (e: any) => toast.error(`Tamper failed: ${e.message || e}`),
  });

  const untamper = useMutation({
    mutationFn: () =>
      apiFetch(
        `/api/voicenow/admin/untamper?seal_id=${effectiveTamperSeal}`,
        { method: "POST" },
      ),
    onSuccess: () => toast.success("Tamper undone"),
    onError: (e: any) => toast.error(`Undo failed: ${e.message || e}`),
  });

  const processFile = useCallback(
    (file: File) => {
      setFilename(file.name);
      const audio = new Audio();
      audio.src = URL.createObjectURL(file);
      audio.addEventListener("loadedmetadata", () => {
        const mins = Math.round((audio.duration / 60) * 10) / 10;
        setMinutes(mins > 0 ? mins : 5);
        URL.revokeObjectURL(audio.src);
      });
      audio.addEventListener("error", () => {
        setMinutes(5);
        URL.revokeObjectURL(audio.src);
      });
    },
    [],
  );

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) processFile(file);
  };

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setIsDragging(false);
      const file = e.dataTransfer.files?.[0];
      if (file) processFile(file);
    },
    [processFile],
  );

  const completedJobs = jobs.filter((j) => j.status === "completed").length;
  const totalMinutes = jobs.reduce((s, j) => s + j.minutes, 0);

  return (
    <div
      data-theme="light"
      style={{
        /* Force light mode color overrides on this entire page */
        colorScheme: "light",
        background: "linear-gradient(135deg, #f0f4ff 0%, #e8f5f3 50%, #f5f0ff 100%)",
        color: "#1a1a2e",
        minHeight: "100vh",
      }}
    >
      {/* ── Header ──────────────────────────────────────────── */}
      <header
        style={{
          background: "linear-gradient(135deg, #5B3FD9 0%, #7C5CE7 60%, #9B7DFF 100%)",
          borderBottom: "1px solid rgba(255,255,255,0.1)",
        }}
        className="shadow-xl shadow-purple-900/20"
      >
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div
              className="w-10 h-10 rounded-xl flex items-center justify-center"
              style={{
                background: "rgba(255,255,255,0.15)",
                backdropFilter: "blur(8px)",
                border: "1px solid rgba(255,255,255,0.2)",
              }}
            >
              <Headphones className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-white font-bold text-xl tracking-tight leading-none">
                VoiceNow
              </h1>
              <p className="text-purple-200 text-xs mt-0.5">
                Speech-to-text API
              </p>
            </div>
          </div>

          <div className="flex items-center gap-4">
            {/* Buyer selector */}
            <div className="flex items-center gap-2">
              <span className="text-purple-200 text-xs font-medium">
                Workspace:
              </span>
              <select
                value={buyerRef}
                onChange={(e) => setBuyerRef(e.target.value)}
                className="text-sm font-medium rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-white/30"
                style={{
                  background: "rgba(255,255,255,0.15)",
                  color: "white",
                  border: "1px solid rgba(255,255,255,0.25)",
                  backdropFilter: "blur(8px)",
                }}
              >
                {buyers.map((b) => (
                  <option
                    key={b.ref}
                    value={b.ref}
                    style={{ color: "#1a1a2e", background: "white" }}
                  >
                    {b.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Admin toggle */}
            <button
              onClick={() => setShowAdmin(!showAdmin)}
              className="p-2 rounded-lg transition-all"
              style={{
                background: showAdmin
                  ? "rgba(255,255,255,0.25)"
                  : "transparent",
                color: showAdmin ? "white" : "rgba(255,255,255,0.6)",
                border: showAdmin
                  ? "1px solid rgba(255,255,255,0.3)"
                  : "1px solid transparent",
              }}
              title="Developer controls"
            >
              <Settings className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

      <div className="max-w-6xl mx-auto px-6 py-8 space-y-6">
        {/* ── Stats bar ───────────────────────────────────────── */}
        <div className="grid grid-cols-3 gap-4">
          {[
            {
              label: "Total jobs",
              value: jobs.length.toLocaleString(),
              icon: Zap,
              color: "#5B3FD9",
              bg: "#f0ecff",
            },
            {
              label: "Sealed",
              value: completedJobs.toLocaleString(),
              icon: Lock,
              color: "#059669",
              bg: "#ecfdf5",
            },
            {
              label: "Minutes processed",
              value: totalMinutes.toLocaleString(),
              icon: Clock,
              color: "#0891b2",
              bg: "#ecfeff",
            },
          ].map((stat) => (
            <div
              key={stat.label}
              className="rounded-2xl p-5 shadow-sm"
              style={{
                background: "white",
                border: "1px solid #e5e7eb",
              }}
            >
              <div className="flex items-center gap-3">
                <div
                  className="w-10 h-10 rounded-xl flex items-center justify-center"
                  style={{ background: stat.bg }}
                >
                  <stat.icon className="w-5 h-5" style={{ color: stat.color }} />
                </div>
                <div>
                  <p
                    className="text-2xl font-bold tabular-nums"
                    style={{ color: "#1a1a2e" }}
                  >
                    {stat.value}
                  </p>
                  <p className="text-xs font-medium" style={{ color: "#6b7280" }}>
                    {stat.label}
                  </p>
                </div>
              </div>
            </div>
          ))}
        </div>

        {/* ── Upload / Run job card ────────────────────────────── */}
        <div
          className="rounded-2xl shadow-sm"
          style={{
            background: "white",
            border: "1px solid #e5e7eb",
          }}
        >
          <div className="p-6">
            <h2
              className="text-lg font-semibold flex items-center gap-2 mb-5"
              style={{ color: "#1a1a2e" }}
            >
              <FileAudio className="w-5 h-5" style={{ color: "#5B3FD9" }} />
              Transcribe audio
            </h2>

            {/* Dropzone */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
              onClick={() => fileRef.current?.click()}
              className="rounded-xl cursor-pointer transition-all mb-5 flex flex-col items-center justify-center py-10 gap-3"
              style={{
                border: isDragging
                  ? "2px dashed #5B3FD9"
                  : "2px dashed #d1d5db",
                background: isDragging ? "#f5f3ff" : "#fafafa",
              }}
            >
              <input
                ref={fileRef}
                type="file"
                accept="audio/*"
                onChange={handleFile}
                className="hidden"
              />
              <div
                className="w-14 h-14 rounded-2xl flex items-center justify-center"
                style={{
                  background: isDragging ? "#ede9fe" : "#f3f4f6",
                }}
              >
                <Upload
                  className="w-6 h-6"
                  style={{ color: isDragging ? "#5B3FD9" : "#9ca3af" }}
                />
              </div>
              <div className="text-center">
                <p
                  className="text-sm font-medium"
                  style={{ color: isDragging ? "#5B3FD9" : "#374151" }}
                >
                  {isDragging
                    ? "Drop your audio file here"
                    : "Click to upload or drag & drop"}
                </p>
                <p className="text-xs mt-1" style={{ color: "#9ca3af" }}>
                  MP3, WAV, M4A, FLAC up to 500 MB
                </p>
              </div>
              {filename && (
                <div
                  className="flex items-center gap-2 mt-2 px-3 py-1.5 rounded-lg text-xs font-medium"
                  style={{
                    background: "#f0ecff",
                    color: "#5B3FD9",
                  }}
                >
                  <FileAudio className="w-3.5 h-3.5" />
                  {filename} &middot; {minutes} min
                </div>
              )}
            </div>

            {/* Controls row */}
            <div className="flex items-center gap-4 flex-wrap">
              <select
                value={project}
                onChange={(e) => setProject(e.target.value)}
                className="rounded-lg px-3 py-2.5 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-purple-300"
                style={{
                  border: "1px solid #e5e7eb",
                  color: "#374151",
                  background: "white",
                }}
              >
                <option value="support-assist">support-assist</option>
                <option value="sales-calls">sales-calls</option>
                <option value="qa">qa</option>
              </select>

              <button
                onClick={() => runJob.mutate()}
                disabled={runJob.isPending}
                className="px-6 py-2.5 rounded-xl text-sm font-semibold text-white transition-all disabled:opacity-50 shadow-md"
                style={{
                  background: runJob.isPending
                    ? "#7C5CE7"
                    : "linear-gradient(135deg, #5B3FD9, #7C5CE7)",
                  boxShadow: "0 4px 14px rgba(91,63,217,0.3)",
                }}
              >
                {runJob.isPending ? "Processing…" : "Transcribe"}
              </button>

              {/* Batch controls */}
              <div
                className="flex items-center gap-3 ml-auto px-4 py-2 rounded-xl"
                style={{
                  background: "#f9fafb",
                  border: "1px solid #e5e7eb",
                }}
              >
                <Layers className="w-4 h-4" style={{ color: "#6b7280" }} />
                <span
                  className="text-xs font-semibold uppercase tracking-wider"
                  style={{ color: "#6b7280" }}
                >
                  Batch
                </span>
                <input
                  type="number"
                  value={batchCount}
                  onChange={(e) => setBatchCount(+e.target.value)}
                  className="rounded-lg px-2 py-1.5 text-sm w-20 focus:outline-none focus:ring-2 focus:ring-purple-300"
                  style={{ border: "1px solid #e5e7eb", color: "#374151" }}
                />
                <span className="text-xs" style={{ color: "#9ca3af" }}>
                  ×
                </span>
                <input
                  type="number"
                  value={batchMinutes}
                  onChange={(e) => setBatchMinutes(+e.target.value)}
                  className="rounded-lg px-2 py-1.5 text-sm w-16 focus:outline-none focus:ring-2 focus:ring-purple-300"
                  style={{ border: "1px solid #e5e7eb", color: "#374151" }}
                  step="0.1"
                />
                <span className="text-xs" style={{ color: "#9ca3af" }}>
                  min
                </span>
                <input
                  value={batchId}
                  onChange={(e) => setBatchId(e.target.value)}
                  className="rounded-lg px-2 py-1.5 text-sm w-24 font-mono focus:outline-none focus:ring-2 focus:ring-purple-300"
                  style={{ border: "1px solid #e5e7eb", color: "#374151" }}
                  placeholder="batch ID"
                />
                <button
                  onClick={() => runBatch.mutate()}
                  disabled={runBatch.isPending}
                  className="px-4 py-1.5 rounded-lg text-sm font-semibold text-white transition-all disabled:opacity-50"
                  style={{ background: "#374151" }}
                >
                  {runBatch.isPending ? "Running…" : "Run batch"}
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* ── Developer controls (collapsible) ─────────────────── */}
        {showAdmin && (
          <div
            className="rounded-2xl shadow-sm overflow-hidden"
            style={{
              background: "white",
              border: "1px solid #fbbf24",
            }}
          >
            <div
              className="px-6 py-3 flex items-center gap-2"
              style={{
                background: "linear-gradient(90deg, #fffbeb, #fef3c7)",
                borderBottom: "1px solid #fde68a",
              }}
            >
              <AlertTriangle className="w-4 h-4" style={{ color: "#d97706" }} />
              <span className="text-sm font-semibold" style={{ color: "#92400e" }}>
                Developer Panel
              </span>
              <span
                className="text-xs ml-2 px-2 py-0.5 rounded-full"
                style={{ background: "#fef3c7", color: "#b45309" }}
              >
                Demo only
              </span>
            </div>

            <div className="p-6 space-y-5">
              {/* Retry bug */}
              <div>
                <label
                  className="text-xs font-semibold uppercase tracking-wider block mb-2"
                  style={{ color: "#6b7280" }}
                >
                  Simulate retry bug
                </label>
                <div className="flex items-center gap-3">
                  <input
                    value={retryBatch}
                    onChange={(e) => setRetryBatch(e.target.value)}
                    className="rounded-lg px-3 py-2 text-sm font-mono w-32 focus:outline-none focus:ring-2 focus:ring-orange-300"
                    style={{
                      border: "1px solid #e5e7eb",
                      color: "#374151",
                      background: "white",
                    }}
                    placeholder="batch ID"
                  />
                  <button
                    onClick={() => retryBug.mutate()}
                    className="px-4 py-2 rounded-lg text-sm font-semibold text-white transition-colors"
                    style={{ background: "#dc2626" }}
                  >
                    <span className="flex items-center gap-1.5">
                      <RotateCcw className="w-3.5 h-3.5" />
                      Fire retry bug
                    </span>
                  </button>
                  {retryBug.isSuccess && (
                    <span
                      className="text-xs font-mono px-2 py-1 rounded"
                      style={{ background: "#f3f4f6", color: "#6b7280" }}
                    >
                      {JSON.stringify(retryBug.data)}
                    </span>
                  )}
                </div>
              </div>

              {/* Tamper controls */}
              <div>
                <label
                  className="text-xs font-semibold uppercase tracking-wider block mb-2"
                  style={{ color: "#6b7280" }}
                >
                  Tamper with seal
                </label>
                <div className="flex items-center gap-3">
                  <input
                    value={tamperSeal || latestSealId}
                    onChange={(e) => setTamperSeal(e.target.value)}
                    placeholder={latestSealId || "seal_acme_000001"}
                    className="rounded-lg px-3 py-2 text-sm font-mono w-52 focus:outline-none focus:ring-2 focus:ring-orange-300"
                    style={{
                      border: "1px solid #e5e7eb",
                      color: "#374151",
                      background: "white",
                    }}
                  />
                  <input
                    type="number"
                    value={tamperMin}
                    onChange={(e) => setTamperMin(+e.target.value)}
                    className="rounded-lg px-3 py-2 text-sm w-20 focus:outline-none focus:ring-2 focus:ring-orange-300"
                    style={{
                      border: "1px solid #e5e7eb",
                      color: "#374151",
                      background: "white",
                    }}
                  />
                  <span className="text-xs" style={{ color: "#9ca3af" }}>
                    min
                  </span>
                  <button
                    onClick={() => tamper.mutate()}
                    className="px-4 py-2 rounded-lg text-sm font-semibold text-white transition-colors"
                    style={{ background: "#dc2626" }}
                  >
                    <span className="flex items-center gap-1.5">
                      <Trash2 className="w-3.5 h-3.5" />
                      Tamper
                    </span>
                  </button>
                  <button
                    onClick={() => untamper.mutate()}
                    className="px-4 py-2 rounded-lg text-sm font-semibold text-white transition-colors"
                    style={{ background: "#6b7280" }}
                  >
                    Undo
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ── Jobs table ──────────────────────────────────────── */}
        <div
          className="rounded-2xl shadow-sm overflow-hidden"
          style={{
            background: "white",
            border: "1px solid #e5e7eb",
          }}
        >
          <div className="px-6 py-5 flex items-center justify-between"
            style={{ borderBottom: "1px solid #f3f4f6" }}
          >
            <h3
              className="font-semibold flex items-center gap-2"
              style={{ color: "#1a1a2e" }}
            >
              <Zap className="w-5 h-5" style={{ color: "#5B3FD9" }} />
              Recent jobs
            </h3>
            {jobs.length > 0 && (
              <span
                className="text-xs font-medium px-2.5 py-1 rounded-full"
                style={{ background: "#f0ecff", color: "#5B3FD9" }}
              >
                {jobs.length} job{jobs.length !== 1 ? "s" : ""}
              </span>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr
                  style={{
                    background: "#f9fafb",
                    borderBottom: "1px solid #f3f4f6",
                  }}
                >
                  {["Job ID", "File", "Minutes", "Project", "Batch", "Status"].map(
                    (h) => (
                      <th
                        key={h}
                        className={`px-5 py-3 text-xs font-semibold uppercase tracking-wider ${
                          h === "Minutes" ? "text-right" : "text-left"
                        }`}
                        style={{ color: "#6b7280" }}
                      >
                        {h}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {jobs.map((j, i) => (
                  <tr
                    key={j.id}
                    style={{
                      borderBottom: "1px solid #f3f4f6",
                      background: i % 2 === 0 ? "white" : "#fafbfc",
                    }}
                    className="transition-colors hover:!bg-purple-50/40"
                  >
                    <td className="px-5 py-3.5">
                      <span
                        className="font-mono text-xs px-2 py-1 rounded"
                        style={{
                          background: "#f3f4f6",
                          color: "#6b7280",
                        }}
                      >
                        {j.id}
                      </span>
                    </td>
                    <td
                      className="px-5 py-3.5 text-sm font-medium"
                      style={{ color: "#374151" }}
                    >
                      {j.filename}
                    </td>
                    <td
                      className="px-5 py-3.5 text-right tabular-nums font-medium"
                      style={{ color: "#374151" }}
                    >
                      {j.minutes}
                    </td>
                    <td className="px-5 py-3.5">
                      <span
                        className="text-xs font-medium px-2 py-1 rounded-md"
                        style={{
                          background: "#f0f4ff",
                          color: "#4f46e5",
                        }}
                      >
                        {j.project}
                      </span>
                    </td>
                    <td className="px-5 py-3.5">
                      {j.batch_id ? (
                        <span
                          className="text-xs font-mono"
                          style={{ color: "#9ca3af" }}
                        >
                          {j.batch_id}
                        </span>
                      ) : (
                        <span style={{ color: "#d1d5db" }}>—</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      {j.status === "completed" ? (
                        <span
                          className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full"
                          style={{
                            background: "#ecfdf5",
                            color: "#059669",
                          }}
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Sealed
                        </span>
                      ) : (
                        <span
                          className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full"
                          style={{
                            background: "#fffbeb",
                            color: "#d97706",
                          }}
                        >
                          <Clock className="w-3.5 h-3.5" />
                          {j.status}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
                {jobs.length === 0 && (
                  <tr>
                    <td colSpan={6} className="py-16 text-center">
                      <div className="flex flex-col items-center gap-3">
                        <div
                          className="w-16 h-16 rounded-2xl flex items-center justify-center"
                          style={{ background: "#f3f4f6" }}
                        >
                          <Mic
                            className="w-7 h-7"
                            style={{ color: "#d1d5db" }}
                          />
                        </div>
                        <div>
                          <p
                            className="text-sm font-medium"
                            style={{ color: "#6b7280" }}
                          >
                            No transcription jobs yet
                          </p>
                          <p className="text-xs mt-1" style={{ color: "#9ca3af" }}>
                            Upload an audio file or run a batch to get started
                          </p>
                        </div>
                      </div>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* ── Footer badge ────────────────────────────────────── */}
        <div className="flex items-center justify-center gap-2 py-6">
          <div
            className="flex items-center gap-2 px-4 py-2 rounded-full"
            style={{
              background: "white",
              border: "1px solid #e5e7eb",
              boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
            }}
          >
            <Shield className="w-4 h-4" style={{ color: "#16A6A1" }} />
            <span className="text-xs" style={{ color: "#6b7280" }}>
              Usage sealed by
            </span>
            <span
              className="text-xs font-bold"
              style={{ color: "#16A6A1" }}
            >
              ProofOfUse
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
