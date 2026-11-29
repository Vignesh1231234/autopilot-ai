"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowRight, Check, FolderGit2, Radar, ScanLine, ShieldCheck, Terminal } from "lucide-react";

const Core = dynamic(() => import("../core"), { ssr: false, loading: () => <div className="core-fallback" /> });
const demos = [
  { name: "Diagnose a computer", icon: Radar, command: "Check my computer and installed tools", plan: ["Read CPU, memory, and disk usage", "Check Git, Node.js, and WinGet availability", "Record measured results in Activity"] },
  { name: "Inspect a repository", icon: FolderGit2, command: "Clone https://github.com/octocat/Hello-World", plan: ["Validate the public GitHub URL", "Clone into the managed workspace", "Verify the checked-out commit"] },
  { name: "Fill a browser form", icon: ScanLine, command: "Fill the practice form", plan: ["Open the local form in an isolated browser", "Fill and read back each field", "Save a screenshot with the verified values"] },
];

export default function Welcome() {
  const scene = useRef<HTMLDivElement>(null);
  const art = useRef<HTMLDivElement>(null);
  const journey = useRef(0);
  const [selected, setSelected] = useState(0);
  const example = demos[selected];

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let cancelled = false;
    let clean: (() => void) | undefined;
    void Promise.all([import("gsap"), import("gsap/ScrollTrigger")]).then(([{ gsap }, { ScrollTrigger }]) => {
      if (cancelled || !scene.current || !art.current) return;
      gsap.registerPlugin(ScrollTrigger);
      const timeline = gsap.context(() => {
        gsap.to(art.current, { scale: 1.42, xPercent: -9, rotation: 12, ease: "none",
          scrollTrigger: { trigger: scene.current, start: "top top", end: "bottom top", scrub: true,
            onUpdate: (self) => { journey.current = self.progress; } } });
      }, scene.current);
      clean = () => timeline.revert();
    });
    return () => { cancelled = true; clean?.(); };
  }, []);

  return <div className="welcome">
    <header><a className="brand" href="/welcome/"><img src="/mark.svg" alt="" width="37" height="37" /><span>AutoPilot <em>AI</em></span></a><a className="secondary" href="/">Open control room <ArrowRight size={15} /></a></header>
    <main>
      <section className="welcome-scene" ref={scene}>
        <div className="welcome-copy"><div className="eyebrow"><span /> WINDOWS DESKTOP COMPANION</div><h1>Stop clicking.<br /><strong>Start commanding.</strong></h1><p>Describe the task. Review what will run. Follow the evidence from your own computer.</p><div className="button-row"><a className="primary" href="/">Open control room <ArrowRight size={17} /></a><a className="secondary" href="#workflows">Explore workflows <ArrowDown size={16} /></a></div></div>
        <div className="welcome-art" ref={art}><Core journey={journey} /></div>
      </section>
      <section className="welcome-demo" id="workflows">
        <div className="eyebrow"><span /> WORKFLOW PREVIEW</div><h2>From request to evidence.</h2><p>Preview the steps a supported task can take before opening the control room.</p>
        <div className="demo-tabs" aria-label="Example workflows">{demos.map(({ name, icon: Icon }, index) => <button className={index === selected ? "picked" : ""} aria-pressed={index === selected} onClick={() => setSelected(index)} key={name}><Icon size={17} />{name}</button>)}</div>
        <div className="panel demo-terminal" key={selected}><h3><Terminal size={16} /> Example plan</h3><code>{example.command}</code><ol>{example.plan.map((line) => <li key={line}><Check size={15} />{line}</li>)}</ol></div>
      </section>
      <section className="welcome-end"><ShieldCheck size={24} /><div><h2>Runs on your device.</h2><p>Review consequential actions before execution. You can opt in to cloud planning when you connect a provider.</p></div><a className="primary" href="/">Open control room <ArrowRight size={17} /></a></section>
    </main>
  </div>;
}
