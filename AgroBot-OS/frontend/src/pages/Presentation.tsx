import {
  ArrowLeft,
  ArrowRight,
  BrainCircuit,
  Expand,
  Leaf,
  Minimize2,
  Play,
  Sprout,
} from "lucide-react";
import { useState } from "react";
import { BotStateSnapshot } from "../types";
import { api, assetUrl } from "../services/api";
import {
  Action,
  Badge,
  Camera,
  Card,
  Metric,
  Notice,
  Notify,
  SectionTitle,
  useData,
} from "../ui";
import { Architecture } from "./About";
export function Presentation({
  state,
  notify,
  onNavigate,
  full,
  setFull,
}: {
  state: BotStateSnapshot;
  notify: Notify;
  onNavigate: (page: string) => void;
  full: boolean;
  setFull: (flag: boolean) => void;
}) {
  const [slide, setSlide] = useState(0),
    { data } = useData(api.getModels);
  const names = [
    "Introduction",
    "System architecture",
    "AI evaluation",
    "Rover demonstration",
    "Crop care demonstration",
    "Limitations & roadmap",
  ];
  const toggle = async () => {
    try {
      if (!full) {
        await document.documentElement.requestFullscreen?.();
        setFull(true);
      } else {
        if (document.fullscreenElement) await document.exitFullscreen();
        setFull(false);
      }
    } catch {
      setFull(!full);
    }
  };
  return (
    <div className="presentation">
      <SectionTitle
        title="Evaluator Presentation"
        description={names[slide] + " · " + (slide + 1) + " / " + names.length}
        actions={
          <>
            <Badge tone="warn">
              {state.simulation_mode
                ? "Laptop simulation"
                : "Hardware connection"}
            </Badge>
            <Action variant="danger" notify={notify} onClick={api.triggerEstop}>
              E-STOP
            </Action>
            <button className="button secondary" onClick={toggle}>
              {full ? <Minimize2 size={16} /> : <Expand size={16} />}{" "}
              {full ? "Exit fullscreen" : "Fullscreen"}
            </button>
          </>
        }
      />
      <Card>
        {slide === 0 && (
          <div className="presentation-hero">
            <div className="tagline">
              <Sprout size={22} /> BIRAC E-YUVA Fellowship
            </div>
            <h1>AgroBot OS 2.0</h1>
            <p>
              Accessible precision agricultural robotics with supervised crop
              mobility, offline AI screening and a water-only demonstration.
            </p>
            <div className="inline-actions">
              <button className="button primary" onClick={() => setSlide(1)}>
                Explore the platform <ArrowRight size={16} />
              </button>
              <button
                className="button secondary"
                onClick={() => onNavigate("overview")}
              >
                Open dashboard
              </button>
            </div>
          </div>
        )}
        {slide === 1 && (
          <>
            <h1>Edge-first architecture</h1>
            <Architecture />
            <p>
              The Pi processes images and runs local services. The ESP32 owns
              real-time PWM, relays and communication timeouts. Browser controls
              are supervised and use an operator lease.
            </p>
          </>
        )}
        {slide === 2 && (
          <>
            <h1>Verified held-out evaluation</h1>
            {data ? (
              <>
                <div className="grid three mt">
                  <Metric
                    label="Dataset"
                    value={data.dataset.total.toLocaleString()}
                    detail="8 condition labels"
                    icon={<Leaf size={19} />}
                  />
                  <Metric
                    label="Original FP32"
                    value={data.original.accuracy + "%"}
                    detail="Held-out accuracy"
                    icon={<BrainCircuit size={19} />}
                  />
                  <Metric
                    label="INT8 model"
                    value={data.int8.accuracy + "%"}
                    detail="Held-out accepted and correct"
                  />
                </div>
                <div className="grid two mt">
                  <img
                    className="model-image"
                    alt="Original confusion matrix"
                    src={assetUrl(data.original.confusion_matrix)}
                  />
                  <img
                    className="model-image"
                    alt="INT8 confusion matrix"
                    src={assetUrl(data.int8.confusion_matrix)}
                  />
                </div>
                <button
                  className="button secondary mt"
                  onClick={() => onNavigate("models")}
                >
                  Open verified model centre
                </button>
              </>
            ) : (
              <Notice>Evaluation artifacts are loading.</Notice>
            )}
          </>
        )}
        {slide === 3 && (
          <>
            <h1>Supervised rover demonstration</h1>
            <div className="grid main-grid mt">
              <Camera state={state} />
              <div>
                <p>
                  Explore manual driving and timed missions through the rover
                  console.
                </p>
                <p className="footer-note">
                  Camera imagery and motion commands are simulated on a laptop.
                  Physical movement requires bench validation.
                </p>
                <button
                  className="button primary mt"
                  onClick={() => onNavigate("rover")}
                >
                  <Play size={16} /> Open rover control
                </button>
                <button
                  className="button secondary mt"
                  onClick={() => onNavigate("missions")}
                >
                  Open mission planner
                </button>
              </div>
            </div>
          </>
        )}
        {slide === 4 && (
          <>
            <h1>AI crop care and smart spraying</h1>
            <p>
              Upload an existing held-out leaf example from the library, run an
              inference and inspect confidence, non-maize rejection and
              uncertainty outcomes.
            </p>
            <div className="grid three mt">
              {data?.dataset.classes
                .slice(0, 3)
                .map((c: any) => (
                  <img
                    key={c.name}
                    className="library-img"
                    src={assetUrl(c.image)}
                    alt={c.name}
                  />
                ))}
            </div>
            <div className="inline-actions mt">
              <button
                className="button primary"
                onClick={() => onNavigate("scanner")}
              >
                Open crop scanner
              </button>
              <button
                className="button secondary"
                onClick={() => onNavigate("spray")}
              >
                Open water demonstration
              </button>
            </div>
          </>
        )}
        {slide === 5 && (
          <>
            <h1>Field validation roadmap</h1>
            <ul className="presentation-list">
              <li>
                Validate actual Pi + ESP32 serial behavior, emergency cutoff,
                motor load and relay wiring.
              </li>
              <li>
                Measure real Pi inference latency and field camera reliability.
              </li>
              <li>
                Expand representative data and confirm agronomic findings with
                local experts.
              </li>
              <li>
                Add verified obstacle and positioning sensors before independent
                autonomy.
              </li>
            </ul>
            <Notice>
              Simulation and historical evaluation results are separate from
              physical hardware validation.
            </Notice>
            <button
              className="button secondary"
              onClick={() => onNavigate("about")}
            >
              Project information
            </button>
          </>
        )}
      </Card>
      <div className="list-row">
        <button
          className="button secondary"
          disabled={slide === 0}
          onClick={() => setSlide((s) => s - 1)}
        >
          <ArrowLeft size={16} /> Previous
        </button>
        <div className="inline-actions">
          {names.map((n, i) => (
            <button
              key={n}
              className={"icon-button " + (i === slide ? "button primary" : "")}
              title={n}
              aria-label={n}
              onClick={() => setSlide(i)}
            >
              {i + 1}
            </button>
          ))}
        </div>
        <button
          className="button primary"
          disabled={slide === names.length - 1}
          onClick={() => setSlide((s) => s + 1)}
        >
          Next <ArrowRight size={16} />
        </button>
      </div>
    </div>
  );
}
