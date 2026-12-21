import { useState } from "react";
import { BookOpen, ExternalLink } from "lucide-react";
import { api, assetUrl } from "../services/api";
import {
  Card,
  Empty,
  human,
  Loading,
  Notice,
  SectionTitle,
  useData,
} from "../ui";

const information: Record<
  string,
  {
    category: string;
    symptoms: string;
    impact: string;
    management: string;
    url: string;
  }
> = {
  Common_Rust: {
    category: "Fungal disease",
    symptoms:
      "Raised reddish-brown pustules on the leaf surface; older pustules darken.",
    impact: "Severe infection may reduce functional leaf tissue.",
    management:
      "Scout affected rows and consider locally adapted resistant varieties. Consult an agricultural extension specialist for confirmation.",
    url: "https://extension.umn.edu/agriculture/crop-production/corn/common-rust-on-corn",
  },
  Leaf_Blight: {
    category: "Leaf disease",
    symptoms:
      "Elongated tan or grey lesions; symptoms vary among blight pathogens.",
    impact:
      "Extensive lesions can reduce photosynthetic area and grain production.",
    management:
      "Use resistant varieties when available, inspect residue and rotation options, and confirm the causal disease.",
    url: "https://extension.umn.edu/agriculture/crop-production/corn/northern-corn-leaf-blight",
  },
  Leaf_Spot: {
    category: "Leaf disease",
    symptoms:
      "Small lesions that may become elongated or rectangular, depending on the pathogen.",
    impact: "Multiple lesions may merge and damage leaf tissue.",
    management:
      "Monitor progression and humidity; consider resistant varieties and rotation. Confirm the specific pathogen before treatment.",
    url: "https://extension.umn.edu/agriculture/crop-production/corn/gray-leaf-spot-on-corn",
  },
  Maize_Streak_Virus: {
    category: "Viral disease",
    symptoms:
      "Pale or yellow linear streaks along leaves, often with stunted growth.",
    impact: "Early infection can impair plant development.",
    management:
      "Monitor leafhopper activity, use locally recommended tolerant varieties and seek extension advice on disease control.",
    url: "https://www.cabi.org/wp-content/uploads/Country-report-Ghana.pdf",
  },
  Fall_Armyworm: {
    category: "Insect pest",
    symptoms: "Chewed leaf areas, ragged whorl damage and larval frass.",
    impact: "Feeding may damage young plants and developing leaves.",
    management:
      "Scout multiple plants and check the whorl for larvae. Follow locally appropriate integrated pest management guidance.",
    url: "https://www.fao.org/fileadmin/templates/fcc/Fall_Armyworm/web_guidance-note-2.pdf",
  },
  Grasshopper: {
    category: "Insect pest",
    symptoms:
      "Irregular chewing, leaf edge damage and visible hopping insects.",
    impact: "Heavy populations can cause significant defoliation.",
    management:
      "Scout field margins and interior populations and assess damage before choosing local management.",
    url: "https://blog-crop-news.extension.umn.edu/2023/08/updated-resource-for-grasshopper.html",
  },
  Leaf_Beetle: {
    category: "Insect pest",
    symptoms:
      "Chewed leaf tissue or shallow feeding marks; beetle identification requires a close inspection.",
    impact: "Damaged foliage can reduce plant vigor.",
    management:
      "Confirm the insect identity and severity, monitor the field and seek locally appropriate integrated pest management advice.",
    url: "https://extension.entm.purdue.edu/publications/ID-405.pdf",
  },
  Healthy: {
    category: "Reference class",
    symptoms:
      "No obvious lesions or pest-feeding damage in the photographed leaf.",
    impact: "A healthy-looking image can still miss early or unseen stress.",
    management:
      "Continue regular scouting and monitor new growth and changing field conditions.",
    url: "https://extension.umn.edu/agriculture/crop-production/corn",
  },
};
export function DiseaseLibrary({
  onHistory,
}: {
  onHistory: (label: string) => void;
}) {
  const { data, error } = useData(api.getModels),
    [search, setSearch] = useState("");
  const classes = (data?.dataset.classes || []).filter((c: any) =>
    human(c.name).toLowerCase().includes(search.toLowerCase()),
  );
  return (
    <>
      <SectionTitle
        title="Disease Library"
        description="Eight reference classes from the AgroBot maize dataset."
        actions={
          <label className="field">
            <span>Search class</span>
            <input
              placeholder="Search disease or pest"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
        }
      />
      <Notice>
        Representative photographs come from the project's held-out test split.
        These broad labels and guidance are educational references; consult
        local agricultural experts for diagnosis and management.
      </Notice>
      {error ? (
        <Notice danger>{error}</Notice>
      ) : !data ? (
        <Loading />
      ) : classes.length ? (
        <div className="grid three">
          {classes.map((c: any) => {
            const info = information[c.name];
            return (
              <Card key={c.name} className="class-card">
                <img
                  src={assetUrl(c.image)}
                  alt={"Dataset example of " + human(c.name)}
                  className="library-img"
                />
                <small>
                  {info.category} · {c.count} dataset images
                </small>
                <h2 style={{ fontSize: 19, margin: "5px 0" }}>
                  {human(c.name)}
                </h2>
                <h3>Symptoms</h3>
                <p>{info.symptoms}</p>
                <h3>Crop impact</h3>
                <p>{info.impact}</p>
                <h3>Management guidance</h3>
                <p>{info.management}</p>
                <div className="inline-actions">
                  <button
                    className="button secondary"
                    onClick={() => onHistory(c.name)}
                  >
                    <BookOpen size={14} /> Detection history
                  </button>
                  <a
                    className="button ghost"
                    target="_blank"
                    rel="noreferrer"
                    href={info.url}
                  >
                    <ExternalLink size={14} /> Reference
                  </a>
                </div>
              </Card>
            );
          })}
        </div>
      ) : (
        <Empty text="No matching classes" />
      )}
    </>
  );
}
