import Layout from "./Layout.jsx";

import Dashboard from "./Dashboard";

import Challenges from "./Challenges";

import Leaderboard from "./Leaderboard";

import Teams from "./Teams";

import Admin from "./Admin";

import Banking from "./Banking";

import Chat from "./Chat";

import Learn from "./Learn";

import Practice from "./Practice";

import Resources from "./Resources";

import CourseDetail from "./CourseDetail";

import LearningModule from "./LearningModule";

import PuzzleChains from "./PuzzleChains";

import Profile from "./Profile";

import OrgManagement from "./OrgManagement";

import TeamManagement from "./TeamManagement";

import { BrowserRouter as Router, Route, Routes, useLocation } from 'react-router-dom';

const PAGES = {
    
    Dashboard: Dashboard,
    
    Challenges: Challenges,
    
    Leaderboard: Leaderboard,
    
    Teams: Teams,
    
    Admin: Admin,
    
    Banking: Banking,
    
    Chat: Chat,
    
    Learn: Learn,
    
    Practice: Practice,
    
    Resources: Resources,
    
    CourseDetail: CourseDetail,
    
    LearningModule: LearningModule,
    
    PuzzleChains: PuzzleChains,
    
    Profile: Profile,
    
    OrgManagement: OrgManagement,
    
    TeamManagement: TeamManagement,
    
}

function _getCurrentPage(url) {
    if (url.endsWith('/')) {
        url = url.slice(0, -1);
    }
    let urlLastPart = url.split('/').pop();
    if (urlLastPart.includes('?')) {
        urlLastPart = urlLastPart.split('?')[0];
    }

    const pageName = Object.keys(PAGES).find(page => page.toLowerCase() === urlLastPart.toLowerCase());
    return pageName || Object.keys(PAGES)[0];
}

// Create a wrapper component that uses useLocation inside the Router context
function PagesContent() {
    const location = useLocation();
    const currentPage = _getCurrentPage(location.pathname);
    
    return (
        <Layout currentPageName={currentPage}>
            <Routes>            
                
                    <Route path="/" element={<Dashboard />} />
                
                
                <Route path="/Dashboard" element={<Dashboard />} />
                
                <Route path="/Challenges" element={<Challenges />} />
                
                <Route path="/Leaderboard" element={<Leaderboard />} />
                
                <Route path="/Teams" element={<Teams />} />
                
                <Route path="/Admin" element={<Admin />} />
                
                <Route path="/Banking" element={<Banking />} />
                
                <Route path="/Chat" element={<Chat />} />
                
                <Route path="/Learn" element={<Learn />} />
                
                <Route path="/Practice" element={<Practice />} />
                
                <Route path="/Resources" element={<Resources />} />
                
                <Route path="/CourseDetail" element={<CourseDetail />} />
                
                <Route path="/LearningModule" element={<LearningModule />} />
                
                <Route path="/PuzzleChains" element={<PuzzleChains />} />
                
                <Route path="/Profile" element={<Profile />} />
                
                <Route path="/OrgManagement" element={<OrgManagement />} />
                
                <Route path="/TeamManagement" element={<TeamManagement />} />
                
            </Routes>
        </Layout>
    );
}

export default function Pages() {
    return (
        <Router>
            <PagesContent />
        </Router>
    );
}