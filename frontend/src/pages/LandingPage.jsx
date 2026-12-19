import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ArrowUpRight, Braces, GitFork, ScanLine, Download } from 'lucide-react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import LensFigure from '../components/common/LensFigure';
import InstallGuideModal from '../components/common/InstallGuideModal';
import ThemeToggle from '../components/common/ThemeToggle';

gsap.registerPlugin(ScrollTrigger);
const features = [
  { title: 'Trace an answer', text: 'Ask a question and open the exact source lines behind each citation.', icon: Braces, route: '/chat' },
  { title: 'Explore dependencies', text: 'Follow imports across modules in an interactive architecture graph.', icon: GitFork, route: '/graph' },
  { title: 'Measure retrieval', text: 'Test your own questions against expected files and compare saved runs.', icon: ScanLine, route: '/eval' },
];

export default function LandingPage() {
  const root = useRef(null);
  const [installGuide, setInstallGuide] = useState(false);
  useEffect(() => {
    const motion = gsap.matchMedia();
    motion.add('(prefers-reduced-motion: no-preference)', () => {
      gsap.from('.hero-copy > *', { y: 18, opacity: 0, duration: .65, stagger: .09 });
      gsap.from('.feature-link', { y: 14, duration: .55, stagger: .08,
        scrollTrigger: { trigger: '.feature-grid', start: 'top 98%' } });
    }, root);
    return () => motion.revert();
  }, []);
  const install = async () => {
    if (!window.deferredPrompt) return setInstallGuide(true);
    await window.deferredPrompt.prompt();
    await window.deferredPrompt.userChoice;
    window.deferredPrompt = null;
  };
  return <div className="lens-page" ref={root}>
    <header className="lens-header"><div className="lens-container nav-inner">
      <Link className="wordmark" to="/"><img src="/favicon.svg" alt="" />RepoLens</Link>
      <nav aria-label="Product"><a href="#capabilities">Capabilities</a><Link to="/graph">Architecture</Link></nav>
      <div className="nav-actions"><ThemeToggle/><Link to="/login" className="quiet-btn">Sign in <ArrowUpRight size={15}/></Link></div>
    </div></header>
    <main className="lens-container">
      <section className="lens-hero"><div className="hero-copy">
        <p className="hero-label"><span className="signal"/> CODEBASE INTELLIGENCE</p>
        <h1>See inside<br/><em>your codebase.</em></h1>
        <p className="hero-lede">Ask questions, follow dependencies, and trace every answer back to the source.</p>
        <div className="hero-actions"><Link to="/signup" className="primary-btn">Open workspace <ArrowRight size={17}/></Link><a href="#capabilities" className="quiet-btn">Explore features</a></div>
      </div><figure className="instrument"><div className="instrument-head"><span><i/> REPOSITORY LENS</span><ScanLine size={17}/></div>
        <LensFigure/>
      </figure></section>
      <section id="capabilities" className="capabilities"><h2>Explore the workspace</h2><div className="feature-grid">
        {features.map(({ title, text, icon: Icon, route }) => <Link to={route} className="feature-link" key={route}><div><Icon size={22}/><ArrowUpRight size={16}/></div><h3>{title}</h3><p>{text}</p></Link>)}
      </div></section>
    </main><footer className="lens-container lens-footer"><span>RepoLens | Maintained by <a href="https://github.com/Namansingh3264">Naman Singh</a></span><button onClick={install}><Download size={15}/> Install app</button></footer>
    <InstallGuideModal isOpen={installGuide} onClose={() => setInstallGuide(false)}/>
  </div>;
}
