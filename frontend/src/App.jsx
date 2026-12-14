import React, { useState, useEffect, useCallback } from 'react';
import API from './api';
import {
  BookOpen, Upload, MessageSquare, Award, LogOut, FileText,
  CheckCircle, HelpCircle, RefreshCw, Download, ArrowRight,
  RotateCcw, Trash2, FileSearch, X, PlusCircle
} from 'lucide-react';

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem('token') || '');
  const [isVerifyingAuth, setIsVerifyingAuth] = useState(true);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [isRegistering, setIsRegistering] = useState(false);

  const [subjects, setSubjects] = useState([]);
  const [selectedSubject, setSelectedSubject] = useState(null);
  const [newSubjectName, setNewSubjectName] = useState('');

  const [sessionId, setSessionId] = useState('');

  const [documents, setDocuments] = useState([]);
  const [uploadFile, setUploadFile] = useState(null);
  const [docType, setDocType] = useState('notes');
  const [loadingUpload, setLoadingUpload] = useState(false);

  // Document Summary Modal State
  const [summaryModal, setSummaryModal] = useState({ open: false, title: '', text: '', loading: false });

  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState('');
  const [loadingChat, setLoadingChat] = useState(false);

  const [activeTab, setActiveTab] = useState('chat'); // 'chat' | 'flashcards' | 'quiz'

  // Flashcards state
  const [flashcards, setFlashcards] = useState([]);
  const [currentCardIdx, setCurrentCardIdx] = useState(0);
  const [showBack, setShowBack] = useState(false);
  const [loadingFlashcards, setLoadingFlashcards] = useState(false);

  // Quiz state (One-by-one wizard)
  const [quizQuestions, setQuizQuestions] = useState([]);
  const [currentQuizIdx, setCurrentQuizIdx] = useState(0);
  const [selectedAnswers, setSelectedAnswers] = useState({});
  const [quizSubmitted, setQuizSubmitted] = useState(false);
  const [loadingQuiz, setLoadingQuiz] = useState(false);

  const getOrCreateSessionId = (subjectId) => {
    const key = `study_session_${subjectId}`;
    let sid = sessionStorage.getItem(key);
    if (!sid) {
      sid = crypto.randomUUID();
      sessionStorage.setItem(key, sid);
    }
    return sid;
  };

  const handleLogout = useCallback(() => {
    localStorage.removeItem('token');
    setToken('');
    setSubjects([]);
    setSelectedSubject(null);
    setSessionId('');
    setDocuments([]);
    setMessages([]);
    setFlashcards([]);
    setQuizQuestions([]);
  }, []);

  useEffect(() => {
    const onUnauthorized = () => handleLogout();
    window.addEventListener('auth:unauthorized', onUnauthorized);
    return () => window.removeEventListener('auth:unauthorized', onUnauthorized);
  }, [handleLogout]);

  const fetchSubjects = useCallback(async () => {
    const res = await API.get('/subjects/');
    setSubjects(res.data);
    if (res.data.length > 0) {
      setSelectedSubject((prev) => {
        if (prev && res.data.some((s) => s.id === prev.id)) {
          return prev;
        }
        return res.data[0];
      });
    } else {
      setSelectedSubject(null);
    }
  }, []);

  // Validate session token on startup or token change
  useEffect(() => {
    const checkAuth = async () => {
      if (!token) {
        setIsVerifyingAuth(false);
        return;
      }
      setIsVerifyingAuth(true);
      try {
        await fetchSubjects();
      } catch (err) {
        handleLogout();
      } finally {
        setIsVerifyingAuth(false);
      }
    };
    checkAuth();
  }, [token, fetchSubjects, handleLogout]);

  const fetchChatHistory = async (subId, sid) => {
    try {
      const res = await API.get('/chat/history', {
        params: { subject_id: subId, session_id: sid },
      });
      const formatted = res.data.flatMap((item) => [
        { sender: 'user', text: item.question },
        { sender: 'ai', text: item.answer, sources: item.sources || [] },
      ]);
      setMessages(formatted);
    } catch (err) {
      console.error(err);
      setMessages([]);
    }
  };

  const fetchDocuments = async (subId) => {
    try {
      const res = await API.get('/documents/', { params: { subject_id: subId } });
      setDocuments(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  const fetchFlashcards = async (subId) => {
    try {
      const res = await API.get(`/study-aids/flashcards/${subId}`);
      setFlashcards(res.data);
      setCurrentCardIdx(0);
      setShowBack(false);
    } catch (err) {
      console.error(err);
    }
  };

  const fetchQuiz = async (subId) => {
    try {
      const res = await API.get(`/study-aids/quiz/${subId}`);
      setQuizQuestions(res.data);
      setCurrentQuizIdx(0);
      setSelectedAnswers({});
      setQuizSubmitted(false);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    if (!selectedSubject) {
      setSessionId('');
      setMessages([]);
      setDocuments([]);
      setFlashcards([]);
      setQuizQuestions([]);
      setCurrentQuizIdx(0);
      setSelectedAnswers({});
      setQuizSubmitted(false);
      return;
    }

    const sid = getOrCreateSessionId(selectedSubject.id);
    setSessionId(sid);
    setCurrentQuizIdx(0);
    setSelectedAnswers({});
    setQuizSubmitted(false);

    fetchChatHistory(selectedSubject.id, sid);
    fetchDocuments(selectedSubject.id);
    fetchFlashcards(selectedSubject.id);
    fetchQuiz(selectedSubject.id);
  }, [selectedSubject]);

  const startNewSession = async () => {
    if (!selectedSubject) return;
    const oldSid = sessionId || sessionStorage.getItem(`study_session_${selectedSubject.id}`);
    const newSid = crypto.randomUUID();
    sessionStorage.setItem(`study_session_${selectedSubject.id}`, newSid);
    setSessionId(newSid);
    setMessages([]);

    if (oldSid) {
      try {
        await API.post(`/chat/sessions/${oldSid}/end`, null, { params: { clear_history: false } });
      } catch (err) {
        console.error(err);
      }
    }

    try {
      await API.post('/chat/sessions/start', { subject_id: selectedSubject.id });
    } catch (err) {
      console.error(err);
    }
  };

  const handleAuth = async (e) => {
    e.preventDefault();
    try {
      if (isRegistering) {
        await API.post('/auth/register', { name: 'Student', email, password, role: 'student' });
        alert('Registration successful! Please login with your credentials.');
        setIsRegistering(false);
        setEmail('');
        setPassword('');
      } else {
        const formData = new URLSearchParams();
        formData.append('username', email);
        formData.append('password', password);
        const res = await API.post('/auth/login', formData, {
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        });

        localStorage.setItem('token', res.data.access_token);
        setToken(res.data.access_token);
        setEmail('');
        setPassword('');
      }
    } catch (err) {
      alert('Authentication failed. Check your email or password.');
    }
  };

  const createSubject = async (e) => {
    e.preventDefault();
    if (!newSubjectName.trim()) return;
    try {
      const res = await API.post('/subjects/', { name: newSubjectName });
      const nextSubjects = [...subjects, res.data];
      setSubjects(nextSubjects);
      setSelectedSubject(res.data);
      setNewSubjectName('');
    } catch (err) {
      console.error(err);
    }
  };

  const deleteSubject = async (subjectId) => {
    if (!window.confirm('Are you sure you want to delete this subject? All associated documents and study aids will be removed.')) return;
    try {
      await API.delete(`/subjects/${subjectId}`);
      sessionStorage.removeItem(`study_session_${subjectId}`);
      const updated = subjects.filter((s) => s.id !== subjectId);
      setSubjects(updated);
      setSelectedSubject(updated.length > 0 ? updated[0] : null);
    } catch (err) {
      alert('Failed to delete subject.');
    }
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!uploadFile || !selectedSubject) return;
    const formData = new FormData();
    formData.append('subject_id', selectedSubject.id);
    formData.append('doc_type', docType);
    formData.append('file', uploadFile);

    setLoadingUpload(true);
    try {
      await API.post('/documents/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      alert('Document uploaded and indexed successfully!');
      fetchDocuments(selectedSubject.id);
      setUploadFile(null);
    } catch (err) {
      alert('Document upload failed.');
    } finally {
      setLoadingUpload(false);
    }
  };

  const deleteDocument = async (docId) => {
    if (!window.confirm('Are you sure you want to delete this document?')) return;
    try {
      await API.delete(`/documents/${docId}`);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
    } catch (err) {
      alert('Failed to delete document.');
    }
  };

  const summarizeDocument = async (docId, filename) => {
    setSummaryModal({ open: true, title: filename, text: '', loading: true });
    try {
      const res = await API.post(`/documents/${docId}/summarize`);
      setSummaryModal({ open: true, title: filename, text: res.data.summary, loading: false });
    } catch (err) {
      setSummaryModal({ open: true, title: filename, text: 'Failed to generate summary.', loading: false });
    }
  };

  const sendQuestion = async (e) => {
    e.preventDefault();
    if (!question.trim() || !selectedSubject || loadingChat) return;
    const activeSessionId = sessionId || getOrCreateSessionId(selectedSubject.id);
    if (!sessionId) {
      setSessionId(activeSessionId);
    }

    const userQ = question;
    setQuestion('');
    setMessages((prev) => [...prev, { sender: 'user', text: userQ }]);
    setLoadingChat(true);

    try {
      const res = await API.post('/chat/', {
        subject_id: selectedSubject.id,
        session_id: activeSessionId,
        question: userQ,
      });
      if (res.data.session_id) {
        sessionStorage.setItem(`study_session_${selectedSubject.id}`, res.data.session_id);
        setSessionId(res.data.session_id);
      }
      setMessages((prev) => [
        ...prev,
        { sender: 'ai', text: res.data.answer, sources: res.data.sources },
      ]);
    } catch (err) {
      setMessages((prev) => [...prev, { sender: 'ai', text: 'Error connecting to RAG service.' }]);
    } finally {
      setLoadingChat(false);
    }
  };

  const generateSingleFlashcard = async () => {
    if (!selectedSubject) return;
    setLoadingFlashcards(true);
    try {
      const res = await API.post(`/study-aids/flashcards/${selectedSubject.id}`);
      setFlashcards((prev) => {
        const next = [...prev, res.data];
        setCurrentCardIdx(next.length - 1);
        return next;
      });
      setShowBack(false);
    } catch (err) {
      alert('Failed to generate flashcard.');
    } finally {
      setLoadingFlashcards(false);
    }
  };

  const deleteFlashcard = async (cardId) => {
    try {
      await API.delete(`/study-aids/flashcards/${cardId}`);
      setFlashcards((prev) => {
        const updated = prev.filter((c) => c.id !== cardId);
        setCurrentCardIdx((idx) => (updated.length === 0 ? 0 : Math.min(idx, updated.length - 1)));
        return updated;
      });
      setShowBack(false);
    } catch (err) {
      alert('Failed to delete flashcard.');
    }
  };

  const generateQuizQuestion = async () => {
    if (!selectedSubject) return;
    setLoadingQuiz(true);
    try {
      const res = await API.post(`/study-aids/quiz/${selectedSubject.id}`);
      const newQuestions = Array.isArray(res.data) ? res.data : [res.data];
      setQuizQuestions((prev) => {
        const merged = [...prev, ...newQuestions];
        setCurrentQuizIdx(merged.length - newQuestions.length);
        return merged;
      });
      setQuizSubmitted(false);
    } catch (err) {
      alert('Failed to generate quiz question.');
    } finally {
      setLoadingQuiz(false);
    }
  };

  const restartQuiz = () => {
    setSelectedAnswers({});
    setCurrentQuizIdx(0);
    setQuizSubmitted(false);
  };

  const exportStudyGuide = () => {
    if (!selectedSubject) return;
    let content = `# Study Guide: ${selectedSubject.name}\n\n`;

    content += `## Flashcards (${flashcards.length})\n`;
    flashcards.forEach((card, idx) => {
      content += `\n### Card ${idx + 1}\n- **Q:** ${card.front}\n- **A:** ${card.back}\n`;
    });

    content += `\n\n## Quiz Questions (${quizQuestions.length})\n`;
    quizQuestions.forEach((q, idx) => {
      content += `\n### Question ${idx + 1}: ${q.question}\n`;
      q.options.forEach((opt, oIdx) => {
        content += `  ${String.fromCharCode(65 + oIdx)}. ${opt}\n`;
      });
      content += `- **Correct Answer:** ${q.correct_answer}\n`;
    });

    const blob = new Blob([content], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${selectedSubject.name.replace(/\s+/g, '_')}_Study_Guide.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (isVerifyingAuth) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center text-slate-400 font-medium">
        Verifying Session...
      </div>
    );
  }

  if (!token) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4">
        <div className="bg-slate-900 p-8 rounded-xl shadow-xl w-full max-w-md border border-slate-800">
          <h2 className="text-2xl font-bold text-white mb-2 text-center flex items-center justify-center gap-2">
            <BookOpen className="text-blue-500" /> Study Companion
          </h2>
          <p className="text-xs text-slate-400 text-center mb-6">Privacy-First AI RAG Workspace</p>

          <form onSubmit={handleAuth} className="space-y-4">
            <div>
              <label className="text-slate-300 text-sm">Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                placeholder="student@example.com"
                className="w-full mt-1 p-2 bg-slate-950 border border-slate-800 rounded text-white focus:outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="text-slate-300 text-sm">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                placeholder="••••••••"
                className="w-full mt-1 p-2 bg-slate-950 border border-slate-800 rounded text-white focus:outline-none focus:border-blue-500"
              />
            </div>
            <button type="submit" className="w-full bg-blue-600 hover:bg-blue-500 text-white p-2 rounded font-semibold transition-all">
              {isRegistering ? 'Register Account' : 'Login'}
            </button>
          </form>

          <button onClick={() => setIsRegistering(!isRegistering)} className="mt-4 text-sm text-blue-400 hover:underline w-full text-center">
            {isRegistering ? 'Already have an account? Login' : "Don't have an account? Register"}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex relative">
      {summaryModal.open && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl w-full max-w-lg p-6 space-y-4 shadow-2xl relative">
            <button
              onClick={() => setSummaryModal({ open: false, title: '', text: '', loading: false })}
              className="absolute top-4 right-4 text-slate-400 hover:text-white"
            >
              <X size={18} />
            </button>
            <h3 className="font-bold text-lg text-blue-400 flex items-center gap-2">
              <FileSearch size={20} /> Summary: {summaryModal.title}
            </h3>
            {summaryModal.loading ? (
              <div className="py-8 text-center text-slate-400 italic flex items-center justify-center gap-2">
                <RefreshCw className="animate-spin" size={18} /> Summarizing document content...
              </div>
            ) : (
              <div className="text-sm text-slate-300 leading-relaxed max-h-80 overflow-y-auto whitespace-pre-wrap bg-slate-950 p-4 rounded border border-slate-800">
                {summaryModal.text}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Sidebar */}
      <div className="w-64 bg-slate-900 border-r border-slate-800 p-4 flex flex-col justify-between">
        <div>
          <div className="flex items-center justify-between mb-6">
            <h1 className="font-bold text-lg text-blue-400 flex items-center gap-2"><BookOpen size={20} /> RAG Companion</h1>
            <button onClick={handleLogout} title="Logout" className="text-slate-400 hover:text-rose-400 transition-colors">
              <LogOut size={18} />
            </button>
          </div>

          <div className="mb-6">
            <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">Subjects</h3>
            <div className="space-y-1 mb-3">
              {subjects.map((sub) => (
                <div key={sub.id} className="flex items-center justify-between group">
                  <button
                    onClick={() => setSelectedSubject(sub)}
                    className={`flex-1 text-left px-3 py-2 rounded text-sm truncate ${selectedSubject?.id === sub.id ? 'bg-blue-600 text-white' : 'text-slate-300 hover:bg-slate-800'}`}
                  >
                    {sub.name}
                  </button>
                  <button onClick={() => deleteSubject(sub.id)} className="text-slate-500 hover:text-rose-400 px-2 opacity-0 group-hover:opacity-100 transition-opacity" title="Delete Subject">
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
            <form onSubmit={createSubject} className="flex gap-2">
              <input
                type="text"
                placeholder="New subject..."
                value={newSubjectName}
                onChange={(e) => setNewSubjectName(e.target.value)}
                className="w-full bg-slate-800 border border-slate-700 p-1.5 rounded text-sm text-white focus:outline-none"
              />
              <button type="submit" className="bg-blue-600 hover:bg-blue-500 px-3 rounded text-sm">+</button>
            </form>
          </div>
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col h-screen overflow-hidden">
        {selectedSubject ? (
          <div className="flex-1 flex overflow-hidden">
            {/* Left Column: Documents & Uploads */}
            <div className="w-1/3 border-r border-slate-800 p-4 overflow-y-auto space-y-6">
              <div>
                <h3 className="font-semibold text-md mb-3 flex items-center gap-2"><Upload size={18} /> Upload Materials</h3>
                <form onSubmit={handleUpload} className="space-y-3 bg-slate-900 p-3 rounded-lg border border-slate-800">
                  <select value={docType} onChange={(e) => setDocType(e.target.value)} className="w-full bg-slate-800 border border-slate-700 p-2 rounded text-sm">
                    <option value="notes">Notes</option>
                    <option value="textbook">Textbook</option>
                    <option value="past_paper">Past Paper</option>
                  </select>
                  <input
                    type="file"
                    onChange={(e) => setUploadFile(e.target.files[0])}
                    className="w-full text-xs text-slate-400 file:mr-4 file:py-2 file:px-4 file:rounded file:border-0 file:text-sm file:font-semibold file:bg-blue-600 file:text-white hover:file:bg-blue-500"
                  />
                  <button type="submit" disabled={loadingUpload} className="w-full bg-emerald-600 hover:bg-emerald-500 text-white py-1.5 rounded text-sm font-semibold flex items-center justify-center gap-2">
                    {loadingUpload ? <RefreshCw className="animate-spin" size={16} /> : <CheckCircle size={16} />}
                    {loadingUpload ? 'Indexing Document...' : 'Upload & Index'}
                  </button>
                </form>
              </div>

              <div>
                <h3 className="font-semibold text-md mb-2 flex items-center gap-2"><FileText size={18} /> Indexed Documents</h3>
                <div className="space-y-2">
                  {documents.length > 0 ? (
                    documents.map((doc) => (
                      <div key={doc.id} className="bg-slate-900 p-3 rounded-lg border border-slate-800 flex flex-col gap-2 text-sm shadow-sm">
                        <div className="flex justify-between items-center">
                          <span className="truncate font-medium text-slate-200">{doc.filename}</span>
                          <button
                            onClick={() => deleteDocument(doc.id)}
                            className="text-slate-500 hover:text-rose-400 text-xs px-1"
                            title="Delete Document"
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>

                        <div className="flex justify-between items-center text-xs pt-1 border-t border-slate-800/60">
                          <span className="text-emerald-400 flex items-center gap-1">
                            <CheckCircle size={12} /> {doc.status}
                          </span>
                          <button
                            onClick={() => summarizeDocument(doc.id, doc.filename)}
                            className="bg-blue-900/60 hover:bg-blue-800 text-blue-300 px-2 py-0.5 rounded border border-blue-700/50 flex items-center gap-1 font-medium"
                          >
                            <FileSearch size={12} /> Summarize
                          </button>
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="text-xs text-slate-500 italic">No documents uploaded for this subject yet.</div>
                  )}
                </div>
              </div>
            </div>

            {/* Right Column: Interactive Tabs */}
            <div className="flex-1 flex flex-col bg-slate-950">
              <div className="p-4 border-b border-slate-800 bg-slate-900 flex justify-between items-center gap-2 flex-wrap">
                <div>
                  <h2 className="font-bold text-lg">{selectedSubject.name}</h2>
                  {sessionId && (
                    <p className="text-[11px] text-slate-400">Session: {sessionId.slice(0, 8)}</p>
                  )}
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                  <button onClick={startNewSession} className="bg-slate-800 hover:bg-slate-700 text-blue-300 px-3 py-1 rounded text-xs flex items-center gap-1 border border-slate-700">
                    <PlusCircle size={14} /> New Session
                  </button>
                  <button onClick={exportStudyGuide} className="bg-slate-800 hover:bg-slate-700 text-slate-200 px-3 py-1 rounded text-xs flex items-center gap-1 border border-slate-700">
                    <Download size={14} /> Export Study Guide (.md)
                  </button>
                  <div className="flex gap-2 bg-slate-950 p-1 rounded border border-slate-800">
                    <button onClick={() => setActiveTab('chat')} className={`px-3 py-1 rounded text-xs font-semibold ${activeTab === 'chat' ? 'bg-blue-600 text-white' : 'text-slate-400'}`}>RAG Chat</button>
                    <button onClick={() => setActiveTab('flashcards')} className={`px-3 py-1 rounded text-xs font-semibold ${activeTab === 'flashcards' ? 'bg-blue-600 text-white' : 'text-slate-400'}`}>Flashcards</button>
                    <button onClick={() => setActiveTab('quiz')} className={`px-3 py-1 rounded text-xs font-semibold ${activeTab === 'quiz' ? 'bg-blue-600 text-white' : 'text-slate-400'}`}>Practice Quiz</button>
                  </div>
                </div>
              </div>

              {activeTab === 'chat' && (
                <div className="flex-1 flex flex-col overflow-hidden">
                  <div className="flex-1 p-4 overflow-y-auto space-y-4">
                    {messages.map((m, idx) => (
                      <div key={idx} className={`flex flex-col ${m.sender === 'user' ? 'items-end' : 'items-start'}`}>
                        <div className={`max-w-xl p-3 rounded-lg text-sm ${m.sender === 'user' ? 'bg-blue-600 text-white' : 'bg-slate-900 border border-slate-800 text-slate-200'}`}>
                          {m.text}
                        </div>
                        {m.sources && m.sources.length > 0 && (
                          <div className="flex gap-2 mt-1 text-xs text-slate-400">
                            <span>Sources:</span>
                            {m.sources.map((s) => (
                              <span key={s.source_id} className="bg-slate-800 px-1.5 py-0.5 rounded">Page {s.page}</span>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                    {loadingChat && <div className="text-slate-400 text-sm italic">Thinking...</div>}
                  </div>
                  <form onSubmit={sendQuestion} className="p-4 border-t border-slate-800 bg-slate-900 flex gap-2">
                    <input
                      type="text"
                      placeholder="Ask a question about your study materials..."
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      className="flex-1 bg-slate-800 border border-slate-700 p-2 rounded text-sm text-white focus:outline-none"
                    />
                    <button type="submit" disabled={loadingChat} className="bg-blue-600 hover:bg-blue-500 disabled:opacity-50 px-4 py-2 rounded text-sm font-semibold flex items-center gap-2">
                      <MessageSquare size={16} /> Ask
                    </button>
                  </form>
                </div>
              )}

              {activeTab === 'flashcards' && (
                <div className="flex-1 p-6 flex flex-col items-center justify-center">
                  <div className="flex justify-between w-full max-w-xl mb-4">
                    <h3 className="font-semibold text-md flex items-center gap-2"><Award size={18} /> Flashcards Deck</h3>
                    <button onClick={generateSingleFlashcard} disabled={loadingFlashcards} className="text-xs bg-blue-600 hover:bg-blue-500 px-3 py-1 rounded flex items-center gap-1 font-semibold">
                      <RefreshCw className={loadingFlashcards ? 'animate-spin' : ''} size={12} />
                      {loadingFlashcards ? 'Generating Card...' : 'Generate Next (+1)'}
                    </button>
                  </div>
                  {loadingFlashcards ? (
                    <div className="text-center text-slate-400 py-20 italic">AI is generating a single flashcard... Please wait.</div>
                  ) : flashcards.length > 0 ? (
                    <div className="w-full max-w-xl bg-slate-900 border border-slate-800 rounded-xl p-8 min-h-[220px] flex flex-col justify-between shadow-lg relative">
                      <button
                        onClick={() => deleteFlashcard(flashcards[currentCardIdx].id)}
                        className="absolute top-4 right-4 text-slate-500 hover:text-rose-400"
                        title="Delete Card"
                      >
                        <Trash2 size={16} />
                      </button>

                      <div className="text-xs text-slate-400">Card {currentCardIdx + 1} of {flashcards.length}</div>
                      <div className="text-center my-6">
                        <p className="text-xs uppercase tracking-widest text-blue-400 mb-2">{showBack ? 'Answer' : 'Question'}</p>
                        <p className="text-lg font-medium">{showBack ? flashcards[currentCardIdx].back : flashcards[currentCardIdx].front}</p>
                      </div>
                      <div className="flex justify-between items-center">
                        <button onClick={() => { setShowBack(false); setCurrentCardIdx((prev) => (prev > 0 ? prev - 1 : flashcards.length - 1)); }} className="px-3 py-1 bg-slate-800 rounded text-sm">Previous</button>
                        <button onClick={() => setShowBack(!showBack)} className="px-4 py-1.5 bg-blue-600 hover:bg-blue-500 rounded text-sm font-semibold">Flip Card</button>
                        <button onClick={() => { setShowBack(false); setCurrentCardIdx((prev) => (prev < flashcards.length - 1 ? prev + 1 : 0)); }} className="px-3 py-1 bg-slate-800 rounded text-sm">Next</button>
                      </div>
                    </div>
                  ) : (
                    <div className="text-center text-slate-500">No flashcards found. Click "Generate Next (+1)" to build cards on demand.</div>
                  )}
                </div>
              )}

              {activeTab === 'quiz' && (
                <div className="flex-1 p-6 overflow-y-auto flex flex-col items-center justify-center">
                  <div className="flex justify-between items-center mb-4 w-full max-w-xl">
                    <h3 className="font-semibold text-md flex items-center gap-2"><HelpCircle size={18} /> Practice Quiz (One by One)</h3>
                    <div className="flex gap-2">
                      {quizQuestions.length > 0 && (
                        <button onClick={restartQuiz} className="text-xs bg-slate-800 hover:bg-slate-700 text-slate-300 px-3 py-1 rounded flex items-center gap-1 border border-slate-700">
                          <RotateCcw size={12} /> Restart
                        </button>
                      )}
                      <button onClick={generateQuizQuestion} disabled={loadingQuiz} className="text-xs bg-blue-600 hover:bg-blue-500 px-3 py-1 rounded flex items-center gap-1 font-semibold">
                        <RefreshCw className={loadingQuiz ? 'animate-spin' : ''} size={12} />
                        {loadingQuiz ? 'Generating Question...' : 'Add Question (+1)'}
                      </button>
                    </div>
                  </div>

                  {loadingQuiz ? (
                    <div className="text-center text-slate-400 py-20 italic">AI is generating your quiz question... Please wait.</div>
                  ) : quizQuestions.length > 0 ? (
                    <div className="w-full max-w-xl">
                      {!quizSubmitted ? (
                        <div className="bg-slate-900 border border-slate-800 p-6 rounded-xl space-y-4 shadow-lg">
                          <div className="flex justify-between text-xs text-slate-400">
                            <span>Question {currentQuizIdx + 1} of {quizQuestions.length}</span>
                            <span>Progress: {Math.round(((currentQuizIdx + 1) / quizQuestions.length) * 100)}%</span>
                          </div>

                          <p className="font-semibold text-base text-slate-100">{quizQuestions[currentQuizIdx].question}</p>

                          <div className="space-y-2 pt-2">
                            {quizQuestions[currentQuizIdx].options.map((opt, optIdx) => {
                              const isSelected = selectedAnswers[currentQuizIdx] === opt;
                              return (
                                <button
                                  key={optIdx}
                                  onClick={() => setSelectedAnswers({ ...selectedAnswers, [currentQuizIdx]: opt })}
                                  className={`w-full text-left p-3 rounded-lg border text-sm transition-all ${
                                    isSelected
                                      ? 'bg-blue-600 border-blue-500 text-white font-medium shadow'
                                      : 'bg-slate-800 border-slate-700 text-slate-300 hover:bg-slate-700'
                                  }`}
                                >
                                  {String.fromCharCode(65 + optIdx)}. {opt}
                                </button>
                              );
                            })}
                          </div>

                          <div className="flex justify-between pt-4 border-t border-slate-800">
                            <button
                              disabled={currentQuizIdx === 0}
                              onClick={() => setCurrentQuizIdx((prev) => Math.max(0, prev - 1))}
                              className="px-3 py-1.5 bg-slate-800 rounded text-sm disabled:opacity-40"
                            >
                              Previous
                            </button>

                            {currentQuizIdx < quizQuestions.length - 1 ? (
                              <button
                                onClick={() => setCurrentQuizIdx((prev) => prev + 1)}
                                className="px-4 py-1.5 bg-blue-600 hover:bg-blue-500 rounded text-sm font-semibold flex items-center gap-1"
                              >
                                Next <ArrowRight size={14} />
                              </button>
                            ) : (
                              <button
                                onClick={() => setQuizSubmitted(true)}
                                className="px-4 py-1.5 bg-emerald-600 hover:bg-emerald-500 rounded text-sm font-semibold text-white"
                              >
                                Submit Quiz & View Score
                              </button>
                            )}
                          </div>
                        </div>
                      ) : (
                        <div className="bg-slate-900 border border-slate-800 p-8 rounded-xl text-center space-y-6 shadow-lg">
                          <h3 className="text-xl font-bold text-emerald-400">Quiz Completed!</h3>

                          {(() => {
                            let score = 0;
                            quizQuestions.forEach((q, idx) => {
                              if (selectedAnswers[idx] === q.correct_answer) score++;
                            });
                            const percentage = Math.round((score / quizQuestions.length) * 100);
                            return (
                              <div className="space-y-2">
                                <p className="text-3xl font-extrabold text-white">{score} / {quizQuestions.length}</p>
                                <p className="text-sm text-slate-400">Your Score: {percentage}%</p>
                              </div>
                            );
                          })()}

                          <div className="flex justify-center gap-3 pt-4">
                            <button onClick={restartQuiz} className="px-4 py-2 bg-blue-600 hover:bg-blue-500 rounded text-sm font-semibold flex items-center gap-2">
                              <RotateCcw size={16} /> Restart Quiz
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="text-center text-slate-500 mt-10">No quiz questions generated yet. Click "Add Question (+1)" above.</div>
                  )}
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="flex-1 flex items-center justify-center text-slate-500 flex-col gap-2">
            <p className="text-lg font-medium">No subject selected</p>
            <p className="text-sm text-slate-600">Create a new subject from the left sidebar to start adding materials.</p>
          </div>
        )}
      </div>
    </div>
  );
}