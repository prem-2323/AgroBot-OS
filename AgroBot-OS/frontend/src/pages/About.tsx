import { useState } from "react";
import {
  ArrowRight,
  BrainCircuit,
  Cpu,
  Droplets,
  FlaskConical,
  Leaf,
  Radio,
  Route,
  Sprout,
  Users,
} from "lucide-react";
import { Card, SectionTitle } from "../ui";
export function Architecture() {
  return (
    <div className="architecture">
      <div className="arch-node">
        <Radio />
        Browser
        <br />
        React dashboard
      </div>
      <ArrowRight size={18} />
      <div className="arch-node">
        <Cpu />
        Raspberry Pi 5<br />
        FastAPI · SQLite
        <br />
        USB camera · ONNX
      </div>
      <ArrowRight size={18} />
      <div className="arch-node">
        <Cpu />
        ESP32
        <br />
        Serial safety controller
      </div>
      <ArrowRight size={18} />
      <div className="arch-node">
        <Droplets />
        Motor &amp; relay
        <br />
        Drive and water
      </div>
    </div>
  );
}
export function About() {
  const [team, setTeam] = useState(localStorage.getItem("agrobot_team") || ""),
    [mentor, setMentor] = useState(
      localStorage.getItem("agrobot_mentor") || "",
    );
  return (
    <>
      <SectionTitle
        title="About AgroBot"
        description="Precision agriculture rover prototype · BIRAC E-YUVA Fellowship evaluation"
      />
      <Card title="Project objective">
        <div className="grid two">
          <div>
            <div className="tagline">
              <Sprout size={20} /> Agricultural problem
            </div>
            <p style={{ marginTop: 10 }}>
              Manual crop scouting is labor-intensive and can delay recognition
              of visible disease or pest damage. AgroBot explores an accessible
              mobile edge-AI workflow for supervised crop inspection and
              localized water demonstration.
            </p>
          </div>
          <div>
            <div className="tagline">
              <FlaskConical size={20} /> Technical innovation
            </div>
            <p style={{ marginTop: 10 }}>
              A single Raspberry Pi runs camera processing, an eight-class
              MobileNetV2 model with maize presence rejection, local data
              collection and a browser-based console. A separate ESP32 manages
              actuator commands and safety timeouts.
            </p>
          </div>
        </div>
      </Card>
      <Card title="System architecture" className="mt">
        <Architecture />
      </Card>
      <div className="grid two mt">
        <Card title="Current prototype capabilities">
          <div className="list-row">
            <Leaf size={20} />
            <span>
              Close-up maize image screening and rejection of non-maize inputs
            </span>
          </div>
          <div className="list-row">
            <Route size={20} />
            <span>
              Manual movement, timed routes and experimental crop-row navigation
            </span>
          </div>
          <div className="list-row">
            <Droplets size={20} />
            <span>
              Bounded, supervised water demonstration and logged spray requests
            </span>
          </div>
          <div className="list-row">
            <BrainCircuit size={20} />
            <span>
              Offline local inference, data history and evaluator simulation
            </span>
          </div>
        </Card>
        <Card title="Future development roadmap">
          <div className="list-row">
            <strong>1</strong>
            <span>
              Verify motor current, driver thermal margin, relay polarity and
              hardware fail-safes.
            </span>
          </div>
          <div className="list-row">
            <strong>2</strong>
            <span>
              Expand real field images across lighting, cultivars and crop
              growth stages.
            </span>
          </div>
          <div className="list-row">
            <strong>3</strong>
            <span>
              Add distance and obstacle sensors, field localization and
              validated autonomy.
            </span>
          </div>
          <div className="list-row">
            <strong>4</strong>
            <span>
              Evaluate agronomic impact with field partners and agronomy
              specialists.
            </span>
          </div>
        </Card>
      </div>
      <Card
        title="Team and mentor information"
        subtitle="Editable locally for evaluator presentation"
        className="mt"
        action={<Users size={20} color="var(--accent)" />}
      >
        <div className="fields">
          <label className="field">
            Project team
            <input
              placeholder="Enter team names"
              value={team}
              onChange={(e) => {
                setTeam(e.target.value);
                localStorage.setItem("agrobot_team", e.target.value);
              }}
            />
          </label>
          <label className="field">
            Mentor / institution
            <input
              placeholder="Enter mentor and institution"
              value={mentor}
              onChange={(e) => {
                setMentor(e.target.value);
                localStorage.setItem("agrobot_mentor", e.target.value);
              }}
            />
          </label>
        </div>
      </Card>
    </>
  );
}
