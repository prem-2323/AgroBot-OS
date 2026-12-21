import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BrainCircuit, Database, Gauge, HardDrive } from "lucide-react";
import { api, assetUrl } from "../services/api";
import {
  Card,
  human,
  Loading,
  Metric,
  Notice,
  SectionTitle,
  useData,
} from "../ui";
import { chartTooltip } from "./Reports";

export function ModelCentre() {
  const { data, error } = useData(api.getModels);
  return (
    <>
      <SectionTitle
        title="AI Model Centre"
        description="Verified evaluation artifacts, dataset composition and actual CPU benchmark results."
      />
      {error ? (
        <Notice danger>{error}</Notice>
      ) : !data ? (
        <Loading />
      ) : (
        <>
          <div className="grid four">
            <Metric
              label="Original FP32 accuracy"
              value={data.original.accuracy + "%"}
              detail="Held-out 732 images"
              icon={<BrainCircuit size={18} />}
            />
            <Metric
              label="INT8 accuracy"
              value={data.int8.accuracy + "%"}
              detail={
                data.int8.evaluation.test.maize_accepted_and_correct +
                " / " +
                data.int8.test_count +
                " correct"
              }
              icon={<Gauge size={18} />}
            />
            <Metric
              label="INT8 model"
              value={(data.int8.bytes / 1e6).toFixed(2) + " MB"}
              detail={
                (100 * (1 - data.int8.bytes / data.original.bytes)).toFixed(1) +
                "% smaller vs original FP32 file"
              }
              icon={<HardDrive size={18} />}
            />
            <Metric
              label="Dataset size"
              value={data.dataset.total.toLocaleString()}
              detail={
                data.dataset.classes.length +
                " labels · " +
                data.dataset.cross_split_groups +
                " cross-split groups"
              }
              icon={<Database size={18} />}
            />
          </div>
          <div className="grid two mt">
            <Card title="Model comparison">
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Metric</th>
                      <th>FP32 baseline</th>
                      <th>INT8 deployment</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>Test accuracy</td>
                      <td>{data.original.accuracy}%</td>
                      <td>{data.int8.accuracy}%</td>
                    </tr>
                    <tr>
                      <td>Macro F1</td>
                      <td>{data.original.macro_f1}%</td>
                      <td>Not reported</td>
                    </tr>
                    <tr>
                      <td>Weighted F1</td>
                      <td>{data.original.weighted_f1}%</td>
                      <td>Not reported</td>
                    </tr>
                    <tr>
                      <td>Size (MB)</td>
                      <td>{(data.original.bytes / 1e6).toFixed(2)}</td>
                      <td>{(data.int8.bytes / 1e6).toFixed(2)}</td>
                    </tr>
                    <tr>
                      <td>Maize presence head</td>
                      <td>Unavailable</td>
                      <td>Supported</td>
                    </tr>
                    <tr>
                      <td>Bean leaves rejected</td>
                      <td>—</td>
                      <td>
                        {data.int8.evaluation.test.non_maize.bean_leaf.rejected}
                        /{data.int8.evaluation.test.non_maize.bean_leaf.total}
                      </td>
                    </tr>
                    <tr>
                      <td>Everyday images rejected</td>
                      <td>—</td>
                      <td>
                        {data.int8.evaluation.test.non_maize.everyday.rejected}/
                        {data.int8.evaluation.test.non_maize.everyday.total}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </Card>
            <Card
              title="Inference benchmark"
              subtitle="Local Windows CPU · 30 measured runs after warm-up"
            >
              <div className="label-value">
                Runtime<strong>ONNX Runtime {data.benchmark.runtime}</strong>
              </div>
              <div className="label-value">
                Execution provider<strong>{data.benchmark.provider}</strong>
              </div>
              <div className="label-value">
                FP32 median / P95
                <strong>
                  {data.benchmark.results.original.median_ms} /{" "}
                  {data.benchmark.results.original.p95_ms} ms
                </strong>
              </div>
              <div className="label-value">
                INT8 median / P95
                <strong>
                  {data.benchmark.results.int8.median_ms} /{" "}
                  {data.benchmark.results.int8.p95_ms} ms
                </strong>
              </div>
              <div className="label-value">
                Threads<strong>{data.benchmark.threads}</strong>
              </div>
              <small>
                {data.benchmark.input}. Raspberry Pi latency requires
                measurement on the actual Pi.
              </small>
            </Card>
          </div>
          <Card
            title="Dataset class distribution"
            subtitle={
              data.dataset.train +
              " train · " +
              data.dataset.validation +
              " validation · " +
              data.dataset.test +
              " test"
            }
            className="mt"
          >
            <div className="chart">
              <ResponsiveContainer>
                <BarChart
                  data={data.dataset.classes.map((c: any) => ({
                    ...c,
                    name: human(c.name),
                  }))}
                >
                  <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
                  <XAxis dataKey="name" angle={-12} interval={0} height={54} />
                  <YAxis />
                  <Tooltip contentStyle={chartTooltip} />
                  <Legend />
                  <Bar dataKey="train" stackId="split" fill="#10b981" />
                  <Bar dataKey="validation" stackId="split" fill="#38bdf8" />
                  <Bar dataKey="test" stackId="split" fill="#fbbf24" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <div className="grid two mt">
            <Card title="Baseline confusion matrix">
              <img
                className="model-image"
                src={assetUrl(data.original.confusion_matrix)}
                alt="Original model confusion matrix from the held-out evaluation"
              />
            </Card>
            <Card title="INT8 confusion matrix">
              <img
                className="model-image"
                src={assetUrl(data.int8.confusion_matrix)}
                alt="INT8 classifier confusion matrix from the held-out evaluation"
              />
            </Card>
          </div>
          <Card
            title="Classification metrics"
            subtitle="Baseline report and local INT8 maize-only re-evaluation, before additional confidence rejection"
            className="mt"
          >
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Class</th>
                    <th>FP32 precision</th>
                    <th>FP32 recall</th>
                    <th>FP32 F1</th>
                    <th>INT8 precision</th>
                    <th>INT8 recall</th>
                    <th>INT8 F1</th>
                    <th>Support</th>
                  </tr>
                </thead>
                <tbody>
                  {data.original.class_metrics.map((m: any) => {
                    const q = data.int8.class_metrics_maize_only?.find(
                      (r: any) => r.label === m.label,
                    );
                    return (
                      <tr key={m.label}>
                        <td>{human(m.label)}</td>
                        <td>{(m.precision * 100).toFixed(2)}%</td>
                        <td>{(m.recall * 100).toFixed(2)}%</td>
                        <td>{(m.f1 * 100).toFixed(2)}%</td>
                        <td>
                          {q ? (q.precision * 100).toFixed(2) + "%" : "—"}
                        </td>
                        <td>{q ? (q.recall * 100).toFixed(2) + "%" : "—"}</td>
                        <td>{q ? (q.f1 * 100).toFixed(2) + "%" : "—"}</td>
                        <td>{m.support}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>
          {data.local_holdout_check && (
            <Card
              title="OS 2.0 local held-out check"
              subtitle="All 732 held-out maize images, evaluated on the Windows CPU"
              className="mt"
            >
              <div className="grid four">
                <Metric
                  label="Original correct"
                  value={data.local_holdout_check.original_correct + " / 732"}
                />
                <Metric
                  label="INT8 correct (presence only)"
                  value={data.local_holdout_check.int8_correct + " / 732"}
                />
                <Metric
                  label="Accepted at 65% confidence"
                  value={
                    (
                      (100 * data.local_holdout_check.v2_accepted) /
                      data.int8.test_count
                    ).toFixed(2) + "% coverage"
                  }
                  detail={
                    data.local_holdout_check.v2_accepted +
                    " / " +
                    data.int8.test_count +
                    " (" +
                    data.local_holdout_check.v2_uncertain +
                    " uncertain)"
                  }
                />
                <Metric
                  label="Correct among accepted"
                  value={
                    (
                      (100 * data.local_holdout_check.v2_correct) /
                      data.local_holdout_check.v2_accepted
                    ).toFixed(2) + "%"
                  }
                  detail={
                    data.local_holdout_check.v2_correct +
                    " accepted and correct"
                  }
                />
              </div>
              <small>
                All {data.dataset.verified_images} image hashes matched the
                stored metadata. The 65% policy is a conservative configurable
                screening threshold and has not been calibrated on field data.
              </small>
            </Card>
          )}
          <Card title="Model and dataset limitations" className="mt">
            <div className="label-value">
              Input
              <strong>RGB · 1 × 3 × 224 × 224 · ImageNet normalization</strong>
            </div>
            <div className="label-value">
              INT8 outputs<strong>8 condition scores + maize presence</strong>
            </div>
            <div className="label-value">
              Leaf presence threshold
              <strong>{data.int8.leaf_threshold.toFixed(5)}</strong>
            </div>
            <div className="label-value">
              Near-duplicate pairs identified
              <strong>{data.dataset.near_duplicate_pairs}</strong>
            </div>
            <div className="label-value">
              Excluded corrupted/conflicting records
              <strong>{data.dataset.excluded}</strong>
            </div>
            <Notice>
              The holdout measures image-level classification on the recorded
              datasets. Rare classes contain only 15 test images each. Broader
              crop, field camera, lighting and pest validation remain pending.
            </Notice>
            <small>Evaluation sources: {data.sources.join(" · ")}</small>
          </Card>
        </>
      )}
    </>
  );
}
