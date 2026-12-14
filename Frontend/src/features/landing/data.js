import {
  Bot,
  Cpu,
  FileText,
  FileVideo,
  Gauge,
  HardHat,
  ScanEye,
  ShieldAlert,
  Waypoints,
} from 'lucide-react';

export const NAV_LINKS = [
  { label: 'Home', href: '#top' },
  { label: 'Product', href: '#product' },
  { label: 'Capabilities', href: '#capabilities' },
  { label: 'How It Works', href: '#how-it-works' },
  { label: 'About', href: '#about' },
  { label: 'Contact', href: '#contact' },
];

export const SECTION_IDS = ['top', 'capabilities', 'how-it-works', 'product', 'about', 'contact'];

export const PILLARS = [
  'PPE & worker detection',
  'Hazard-zone geometry',
  'Deterministic risk engine',
  'Grounded safety assistant',
];

export const CAPABILITIES = [
  {
    id: 'ppe',
    index: '01',
    title: 'PPE Compliance Detection',
    body: 'Detect workplace safety equipment such as helmets, safety vests and other supported PPE categories.',
    icon: HardHat,
    span: 'md:col-span-2 lg:col-span-3',
    feature: true,
  },
  {
    id: 'tracking',
    index: '02',
    title: 'Worker Tracking',
    body: 'Track detected workers across processed video frames to support consistent monitoring.',
    icon: ScanEye,
    span: 'md:col-span-2 lg:col-span-3',
  },
  {
    id: 'hazard',
    index: '03',
    title: 'Hazard-Zone Monitoring',
    body: 'Define hazardous areas and identify geometric intrusion events from recorded video.',
    icon: ShieldAlert,
    span: 'md:col-span-2 lg:col-span-2',
  },
  {
    id: 'risk',
    index: '04',
    title: 'Risk Assessment',
    body: "Evaluate safety events using the platform's deterministic risk assessment engine.",
    icon: Gauge,
    span: 'md:col-span-1 lg:col-span-2',
  },
  {
    id: 'assistant',
    index: '05',
    title: 'AI Safety Assistant',
    body: "Ask safety-related questions and receive grounded responses through the platform's retrieval-augmented generation system.",
    icon: Bot,
    span: 'md:col-span-1 lg:col-span-2',
  },
];

export const STAGES = [
  {
    num: '01',
    title: 'Upload Video',
    body: 'Provide recorded workplace footage for analysis.',
    meta: 'Recorded footage',
    tags: ['Source file', 'Recorded video'],
    icon: FileVideo,
  },
  {
    num: '02',
    title: 'AI Detection',
    body: 'Detect workers and supported PPE categories in the video.',
    meta: 'Vision analysis',
    tags: ['Worker detection', 'PPE categories'],
    icon: Cpu,
  },
  {
    num: '03',
    title: 'Risk & Hazard Analysis',
    body: 'Track workers, evaluate configured hazard zones and process safety events.',
    meta: 'Deterministic analysis',
    tags: ['Worker tracking', 'Hazard zones', 'Risk events'],
    icon: Waypoints,
  },
  {
    num: '04',
    title: 'Reports & Safety Insights',
    body: 'Review processed results, incidents and available safety reports.',
    meta: 'Review & reporting',
    tags: ['Incidents', 'Evidence', 'Reports'],
    icon: FileText,
  },
];

export const PRODUCT_POINTS = [
  'Annotated video playback from processed footage.',
  'Detection, tracking and risk events in one review workflow.',
  'Incidents, evidence and reports kept together for supervisors.',
  "A grounded safety assistant built on the platform's own data.",
];

export const PRINCIPLES = [
  {
    index: '01',
    title: 'Computer vision',
    body: 'Detection and tracking applied to recorded workplace video.',
  },
  {
    index: '02',
    title: 'Structured risk',
    body: 'Deterministic evaluation of safety events against configured hazard zones.',
  },
  {
    index: '03',
    title: 'Grounded intelligence',
    body: "Retrieval-augmented responses drawn from the platform's own safety data.",
  },
];

export const TEAM_PLACEHOLDERS = [
  { index: '01' },
  { index: '02' },
  { index: '03' },
  { index: '04' },
];
