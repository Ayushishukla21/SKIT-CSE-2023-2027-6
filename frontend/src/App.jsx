import { lazy, Suspense } from 'react'
import { Routes, Route } from 'react-router-dom'
import Navbar from './components/Navbar'
import Footer from './components/Footer'
import LoadingSpinner from './components/LoadingSpinner'
import { isMockMode } from './services/api'

// Route-level code splitting: each page is downloaded when first visited.
const HomePage = lazy(() => import('./pages/HomePage'))
const ComparePage = lazy(() => import('./pages/ComparePage'))
const ComparisonPage = lazy(() => import('./pages/ComparisonPage'))
const RecommendationsPage = lazy(() => import('./pages/RecommendationsPage'))
const BudgetPage = lazy(() => import('./pages/BudgetPage'))
const AlertsPage = lazy(() => import('./pages/AlertsPage'))
const AssistantPage = lazy(() => import('./pages/AssistantPage'))
const NotFoundPage = lazy(() => import('./pages/NotFoundPage'))

function App() {
  return (
    <div className="d-flex flex-column min-vh-100">
      {isMockMode && (
        <div className="sc-mock-banner" role="status">
          Mock mode (VITE_USE_MOCK=true): sample data only. Prices are not real and several features are disabled.
        </div>
      )}
      <Navbar />
      <main className="flex-grow-1">
        <Suspense fallback={<LoadingSpinner label="Loading page..." />}>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/compare" element={<ComparePage />} />
            <Route path="/compare/:productId" element={<ComparisonPage />} />
            <Route path="/recommendations" element={<RecommendationsPage />} />
            <Route path="/budget" element={<BudgetPage />} />
            <Route path="/alerts" element={<AlertsPage />} />
            <Route path="/assistant" element={<AssistantPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </Suspense>
      </main>
      <Footer />
    </div>
  )
}

export default App
