import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import Register from './pages/Register'
import Login from './pages/Login'
import Projects from './pages/Projects'
import NewProject from './pages/NewProject'
import ProjectDetail from './pages/ProjectDetail'
import Clarifications from './pages/Clarifications'
import TestCaseReview from './pages/TestCaseReview'
import RunsList from './pages/RunsList'
import RunResults from './pages/RunResults'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/projects" replace />} />
        <Route path="/register" element={<Register />} />
        <Route path="/login" element={<Login />} />
        <Route path="/projects" element={<Projects />} />
        <Route path="/projects/new" element={<NewProject />} />
        <Route path="/projects/:id" element={<ProjectDetail />} />
        <Route path="/projects/:id/clarifications" element={<Clarifications />} />
        <Route path="/projects/:id/test-cases" element={<TestCaseReview />} />
        <Route path="/projects/:id/runs" element={<RunsList />} />
        <Route path="/runs/:runId" element={<RunResults />} />
      </Routes>
    </BrowserRouter>
  )
}
