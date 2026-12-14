import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import Landing from '../pages/Landing';
import Login from '../pages/Login';
import DashboardLayout from '../layouts/DashboardLayout';
import Overview from '../pages/Overview';
import VideoAnalysis from '../pages/VideoAnalysis';
import SafetyOperations from '../pages/SafetyOperations';
import HazardZones from '../pages/HazardZones';
import Incidents from '../pages/Incidents';
import IncidentDetail from '../pages/IncidentDetail';
import Workers from '../pages/Workers';
import Reports from '../pages/Reports';
import AIAssistant from '../pages/AIAssistant';
import AIReports from '../pages/AIReports';
import Settings from '../pages/Settings';

function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/app" element={<DashboardLayout />}>
        <Route index element={<Navigate to="/app/overview" replace />} />
        <Route path="overview" element={<Overview />} />
        <Route path="video-analysis" element={<VideoAnalysis />} />
        <Route path="safety-operations" element={<SafetyOperations />} />
        <Route path="hazard-zones" element={<HazardZones />} />
        <Route path="incidents" element={<Incidents />} />
        <Route path="incidents/:id" element={<IncidentDetail />} />
        <Route path="workers" element={<Workers />} />
        <Route path="ai-reports" element={<AIReports />} />
        <Route path="ai-assistant" element={<AIReports initialTab="assistant" />} />
        <Route path="worker-reports" element={<AIReports initialTab="worker" />} />
        <Route path="analysis-reports" element={<AIReports initialTab="analysis" />} />
        <Route path="report-history" element={<AIReports initialTab="history" />} />
        <Route path="reports" element={<AIReports initialTab="history" />} />
        <Route path="settings" element={<Settings />} />
      </Route>
    </Routes>
  );
}

export default App;
