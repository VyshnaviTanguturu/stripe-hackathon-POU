import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import {
  Bot,
  Lock,
  Settings,
  AlertTriangle,
  Layers,
  Zap,
  Shield,
  RotateCcw,
  Trash2,
  CheckCircle2,
  Clock,
  Send,
} from "lucide-react";
import { toast } from "sonner";

interface Buyer {
  ref: string;
  name: string;
  stripe_customer_id: string;
}

interface Run {
  id: string;
  task: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  tool_calls: number;
  cost_cents: number;
  tokens: number;
  project: string;
  status: string;
  batch_id: string | null;
  completed_at: string | null;
}

/* ------------------------------------------------------------------ */
/*  AgentNow – standalone AI agent SaaS UI                            */
/* ------------------------------------------------------------------ */
export default function AgentNowApp() {
  const qc = useQueryClient();
  const [buyerRef, setBuyerRef] = useState("acme");
  const [task, setTask] = useState("Summarize these 3 support tickets");
  const [model, setModel] = useState("claude-haiku-4-20250514");
  const [project, setProject] = useState("support-assist");
  const [batchCount, setBatchCount] = useState(400);
  const [batchId, setBatchId] = useState("b_0417");
  const [showAdmin, setShowAdmin] = useState(false);
  const [tamperSeal, setTamperSeal] = useState("");
  const [tamperTokens, setTamperTokens] = useState(50);
  const [retryBatch, setRetryBatch] = useState("");

  const { data: buyers = [] } = useQuery<Buyer[]>({
    queryKey: ["an-buyers"],
    queryFn: () => apiFetch("/api/agentnow/buyers"),
  });

  const { data: runs = [] } = useQuery<Run[]>({
    queryKey: ["an-runs", buyerRef],
    queryFn: () =>
      apiFetch(`/api/agentnow/runs?buyer_ref=${buyerRef}&limit=20`),
    refetchInterval: 2000,
  });

  // Auto-populate tamper seal from latest completed run
  const latestSealId =
    runs.length > 0
      ? `seal_${buyerRef}_${String(runs.length).padStart(6, "0")}`
      : "";
  const effectiveTamperSeal = tamperSeal || latestSealId;

  const runTask = useMutation({
    mutationFn: () =>
      apiFetch("/api/agentnow/runs", {
        method: "POST",
        body: JSON.stringify({
          buyer_ref: buyerRef,
          task,
          model,
          project,
        }),
      }),
    onSuccess: (data: any) => {
      qc.invalidateQueries({ queryKey: ["an-runs"] });
      toast.success(`Sealed by ProofOfUse \u00b7 ${data?.seal_id ?? "done"}`);
      if (data?.seal_id) setRetryBatch(data.seal_id);
    },
    onError: (e: any) => toast.error(`Run failed: ${e.message || e}`),
  });

  const runBatch = useMutation({
    mutationFn: () =>
      apiFetch("/api/agentnow/batches", {
        method: "POST",
        body: JSON.stringify({
          buyer_ref: buyerRef,
          count: batchCount,
          project,
          batch_id: batchId,
          api_key_id: "key_a91",
          ip: "203.0.113.24",
        }),
      }),
    onSuccess: (data: any) => {
      qc.invalidateQueries({ queryKey: ["an-runs"] });
      toast.success(`Batch done: ${data?.seal_count ?? 0} seals`);
      if (data?.batch_id) setRetryBatch(data.batch_id);
    },
    onError: (e: any) => toast.error(`Batch failed: ${e.message || e}`),
  });

  const retryBug = useMutation({
    mutationFn: () =>
      apiFetch("/api/agentnow/admin/retry-bug", {
        method: "POST",
        body: JSON.stringify({ batch_id: retryBatch }),
      }),
    onSuccess: () => toast.success("Retry bug fired"),
    onError: (e: any) => toast.error(`Retry bug failed: ${e.message || e}`),
  });

  const tamper = useMutation({
    mutationFn: () =>
      apiFetch("/api/agentnow/admin/tamper", {
        method: "POST",
        body: JSON.stringify({
          seal_id: effectiveTamperSeal,
          tokens: tamperTokens,
        }),
      }),
    onSuccess: () =>
      toast.success(`Seal ${effectiveTamperSeal} tampered (${tamperTokens} tokens)`),
    onError: (e: any) => toast.error(`Tamper failed: ${e.message || e}`),
  });

  const untamper = useMutation({
    mutationFn: () =>
      apiFetch(
        `/api/agentnow/admin/untamper?seal_id=${effectiveTamperSeal}`,
        { method: "POST" },
      ),
    onSuccess: () => toast.success("Tamper undone"),
    onError: (e: any) => toast.error(`Undo failed: ${e.message || e}`),
  });

  const completedRuns = runs.filter((r) => r.status === "completed").length;
  const totalTokens = runs.reduce((s, r) => s + r.tokens, 0);

  return (
    <div
      data-theme="light"
      style={{
        colorScheme: "light",
        background: "linear-gradient(135deg, #ecfeff 0%, #e0f7fa 50%, #f0fdfa 100%)",
        color: "#1a1a2e",
        minHeight: "100vh",
      }}
    >
      {/* -- Header ------------------------------------------------ */}
      <header
        style={{
          background: "linear-gradient(135deg, #0891b2 0%, #06b6d4 60%, #22d3ee 100%)",
          borderBottom: "1px solid rgba(255,255,255,0.1)",
        }}
        className="shadow-xl shadow-cyan-900/20"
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
              <Bot className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-white font-bold text-xl tracking-tight leading-none">
                AgentNow
              </h1>
              <p className="text-cyan-100 text-xs mt-0.5">
                AI Agent Platform
              </p>
            </div>
          </div>

          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2">
              <span className="text-cyan-100 text-xs font-medium">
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
        {/* -- Stats bar ------------------------------------------- */}
        <div className="grid grid-cols-3 gap-4">
          {[
            {
              label: "Total runs",
              value: runs.length.toLocaleString(),
              icon: Zap,
              color: "#0891b2",
              bg: "#ecfeff",
            },
            {
              label: "Sealed",
              value: completedRuns.toLocaleString(),
              icon: Lock,
              color: "#059669",
              bg: "#ecfdf5",
            },
            {
              label: "Tokens processed",
              value: Math.round(totalTokens * 1000).toLocaleString(),
              icon: Clock,
              color: "#7c3aed",
              bg: "#f5f3ff",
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

        {/* -- Task input card ------------------------------------- */}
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
              <Bot className="w-5 h-5" style={{ color: "#0891b2" }} />
              Run Agent Task
            </h2>

            {/* Task textarea */}
            <textarea
              value={task}
              onChange={(e) => setTask(e.target.value)}
              rows={3}
              className="w-full rounded-xl px-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-300 resize-none mb-4"
              style={{
                border: "1px solid #e5e7eb",
                color: "#374151",
                background: "#fafafa",
              }}
              placeholder="Describe the task for the AI agent..."
            />

            {/* Controls row */}
            <div className="flex items-center gap-4 flex-wrap">
              <select
                value={model}
                onChange={(e) => setModel(e.target.value)}
                className="rounded-lg px-3 py-2.5 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-cyan-300"
                style={{
                  border: "1px solid #e5e7eb",
                  color: "#374151",
                  background: "white",
                }}
              >
                <option value="claude-haiku-4-20250514">claude-haiku-4</option>
              </select>

              <select
                value={project}
                onChange={(e) => setProject(e.target.value)}
                className="rounded-lg px-3 py-2.5 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-cyan-300"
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
                onClick={() => runTask.mutate()}
                disabled={runTask.isPending}
                className="px-6 py-2.5 rounded-xl text-sm font-semibold text-white transition-all disabled:opacity-50 shadow-md flex items-center gap-2"
                style={{
                  background: runTask.isPending
                    ? "#06b6d4"
                    : "linear-gradient(135deg, #0891b2, #06b6d4)",
                  boxShadow: "0 4px 14px rgba(8,145,178,0.3)",
                }}
              >
                <Send className="w-4 h-4" />
                {runTask.isPending ? "Running..." : "Run Agent"}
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
                  className="rounded-lg px-2 py-1.5 text-sm w-20 focus:outline-none focus:ring-2 focus:ring-cyan-300"
                  style={{ border: "1px solid #e5e7eb", color: "#374151" }}
                />
                <span className="text-xs" style={{ color: "#9ca3af" }}>
                  runs
                </span>
                <input
                  value={batchId}
                  onChange={(e) => setBatchId(e.target.value)}
                  className="rounded-lg px-2 py-1.5 text-sm w-24 font-mono focus:outline-none focus:ring-2 focus:ring-cyan-300"
                  style={{ border: "1px solid #e5e7eb", color: "#374151" }}
                  placeholder="batch ID"
                />
                <button
                  onClick={() => runBatch.mutate()}
                  disabled={runBatch.isPending}
                  className="px-4 py-1.5 rounded-lg text-sm font-semibold text-white transition-all disabled:opacity-50"
                  style={{ background: "#374151" }}
                >
                  {runBatch.isPending ? "Running..." : "Run batch"}
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* -- Developer controls (collapsible) -------------------- */}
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
                    value={tamperTokens}
                    onChange={(e) => setTamperTokens(+e.target.value)}
                    className="rounded-lg px-3 py-2 text-sm w-20 focus:outline-none focus:ring-2 focus:ring-orange-300"
                    style={{
                      border: "1px solid #e5e7eb",
                      color: "#374151",
                      background: "white",
                    }}
                  />
                  <span className="text-xs" style={{ color: "#9ca3af" }}>
                    K tokens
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

        {/* -- Runs table ------------------------------------------ */}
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
              <Zap className="w-5 h-5" style={{ color: "#0891b2" }} />
              Recent runs
            </h3>
            {runs.length > 0 && (
              <span
                className="text-xs font-medium px-2.5 py-1 rounded-full"
                style={{ background: "#ecfeff", color: "#0891b2" }}
              >
                {runs.length} run{runs.length !== 1 ? "s" : ""}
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
                  {["Run ID", "Task", "Model", "In Tokens", "Out Tokens", "Tools", "Cost", "Status"].map(
                    (h) => (
                      <th
                        key={h}
                        className={`px-5 py-3 text-xs font-semibold uppercase tracking-wider ${
                          ["In Tokens", "Out Tokens", "Tools", "Cost"].includes(h)
                            ? "text-right"
                            : "text-left"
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
                {runs.map((r, i) => (
                  <tr
                    key={r.id}
                    style={{
                      borderBottom: "1px solid #f3f4f6",
                      background: i % 2 === 0 ? "white" : "#fafbfc",
                    }}
                    className="transition-colors hover:!bg-cyan-50/40"
                  >
                    <td className="px-5 py-3.5">
                      <span
                        className="font-mono text-xs px-2 py-1 rounded"
                        style={{
                          background: "#f3f4f6",
                          color: "#6b7280",
                        }}
                      >
                        {r.id.length > 24 ? r.id.slice(0, 24) + "..." : r.id}
                      </span>
                    </td>
                    <td
                      className="px-5 py-3.5 text-sm font-medium max-w-[300px] truncate"
                      style={{ color: "#374151" }}
                      title={r.task}
                    >
                      {r.task}
                    </td>
                    <td className="px-5 py-3.5">
                      <span
                        className="text-xs font-medium px-2 py-1 rounded-md"
                        style={{
                          background: "#f0fdfa",
                          color: "#0d9488",
                        }}
                      >
                        {r.model.replace("claude-haiku-4-20250514", "haiku-4")}
                      </span>
                    </td>
                    <td
                      className="px-5 py-3.5 text-right tabular-nums"
                      style={{ color: "#374151" }}
                    >
                      {r.input_tokens.toLocaleString()}
                    </td>
                    <td
                      className="px-5 py-3.5 text-right tabular-nums"
                      style={{ color: "#374151" }}
                    >
                      {r.output_tokens.toLocaleString()}
                    </td>
                    <td
                      className="px-5 py-3.5 text-right tabular-nums"
                      style={{ color: "#374151" }}
                    >
                      {r.tool_calls}
                    </td>
                    <td
                      className="px-5 py-3.5 text-right tabular-nums font-medium"
                      style={{ color: "#374151" }}
                    >
                      ${(r.cost_cents / 100).toFixed(2)}
                    </td>
                    <td className="px-5 py-3.5">
                      {r.status === "completed" ? (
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
                          {r.status}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
                {runs.length === 0 && (
                  <tr>
                    <td colSpan={8} className="py-16 text-center">
                      <div className="flex flex-col items-center gap-3">
                        <div
                          className="w-16 h-16 rounded-2xl flex items-center justify-center"
                          style={{ background: "#f3f4f6" }}
                        >
                          <Bot
                            className="w-7 h-7"
                            style={{ color: "#d1d5db" }}
                          />
                        </div>
                        <div>
                          <p
                            className="text-sm font-medium"
                            style={{ color: "#6b7280" }}
                          >
                            No agent runs yet
                          </p>
                          <p className="text-xs mt-1" style={{ color: "#9ca3af" }}>
                            Enter a task and click Run Agent to get started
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

        {/* -- Footer badge ---------------------------------------- */}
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
