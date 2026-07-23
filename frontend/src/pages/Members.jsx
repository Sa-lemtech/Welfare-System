import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../api/axios';
import {
  Users, UserPlus, CheckCircle, XCircle, Search,
  Eye, FileText, Send, Smartphone, Loader, X
} from 'lucide-react';

export default function Members() {
  const navigate = useNavigate();
  const [members, setMembers] = useState([]);
  const [selectedMember, setSelectedMember] = useState(null);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Registration Form State
  const [showModal, setShowModal] = useState(false);
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [nationalId, setNationalId] = useState('');
  const [address, setAddress] = useState('');
  const [docUrl, setDocUrl] = useState('');

  // Manual STK Push Savings State
  const [showStkModal, setShowStkModal] = useState(false);
  const [stkAmount, setStkAmount] = useState('');
  const [stkLoading, setStkLoading] = useState(false);

  const fetchMembers = async () => {
    setLoading(true);
    const token = localStorage.getItem('token');
    if (!token || token === 'null' || token === 'undefined') {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      navigate('/login');
      return;
    }
    try {
      const res = await api.get('/api/v1/members/');
      setMembers(res.data);
    } catch (err) {
      console.error("Fetch members error:", err);
      if (err.response?.status === 401) {
        localStorage.removeItem('token');
        localStorage.removeItem('user');
        navigate('/login');
        return;
      }
      // No fallback mock data allowed. Database registry is the single source of truth.
      setMembers([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchMembers();
  }, []);

  const handleRegister = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    const token = localStorage.getItem('token');
    if (!token || token === 'null' || token === 'undefined') {
      alert("Authentication required. Please log in to create a member record.");
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      navigate('/login');
      return;
    }
    try {
      await api.post('/api/v1/members/', {
        full_name: name,
        phone_number: phone,
        national_id: nationalId,
        address: address,
        document_url: docUrl
      });
      setShowModal(false);
      setName('');
      setPhone('');
      setNationalId('');
      setAddress('');
      setDocUrl('');
      fetchMembers();
    } catch (err) {
      if (err.response?.status === 401) {
        alert("Session expired or unauthorized. Please log in again.");
        localStorage.removeItem('token');
        localStorage.removeItem('user');
        navigate('/login');
        return;
      }
      alert(err.response?.data?.detail || "Error registering member.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerifyKyc = async (memberId, approved) => {
    const token = localStorage.getItem('token');
    if (!token || token === 'null' || token === 'undefined') {
      alert("Authentication required. Please log in to perform KYC verification.");
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      navigate('/login');
      return;
    }
    try {
      const res = await api.post(`/api/v1/members/${memberId}/verify-kyc?approved=${approved}`, {});
      alert(`KYC verification completed! Member status set to: ${res.data.status}`);
      fetchMembers();
      setSelectedMember(null);
    } catch (err) {
      if (err.response?.status === 401) {
        alert("Session expired or unauthorized. Please log in again.");
        localStorage.removeItem('token');
        localStorage.removeItem('user');
        navigate('/login');
        return;
      }
      alert(err.response?.data?.detail || "Error verifying member KYC.");
    }
  };

  const handleStkPush = async (e) => {
    e.preventDefault();
    if (!selectedMember) return;
    setStkLoading(true);
    const token = localStorage.getItem('token');
    if (!token || token === 'null' || token === 'undefined') {
      alert("Authentication required. Please log in to dispatch STK push.");
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      navigate('/login');
      return;
    }
    try {
      await api.post('/api/v1/mpesa/stkpush', {
        member_id: selectedMember.id,
        amount: parseFloat(stkAmount),
        phone_number: selectedMember.phone_number
      });
      alert(`STK Push prompt dispatched to ${selectedMember.phone_number} for KES ${stkAmount}!`);
      setShowStkModal(false);
      setStkAmount('');
    } catch (err) {
      if (err.response?.status === 401) {
        alert("Session expired or unauthorized. Please log in again.");
        localStorage.removeItem('token');
        localStorage.removeItem('user');
        navigate('/login');
        return;
      }
      alert(err.response?.data?.detail || "Error dispatching payment STK push.");
    } finally {
      setStkLoading(false);
    }
  };

  const filteredMembers = members.filter(m =>
    m.full_name.toLowerCase().includes(search.toLowerCase()) ||
    m.phone_number.includes(search)
  );

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-bold text-white">Member Registry</h2>
          <p className="text-slate-400 text-sm">Register welfare participants, manage verification documents, and audit balances.</p>
        </div>
        <button
          onClick={() => {
            const token = localStorage.getItem('token');
            if (!token || token === 'null' || token === 'undefined') {
              alert("Authentication required. Please log in to register a member.");
              navigate('/login');
              return;
            }
            setShowModal(true);
          }}
          className="flex items-center gap-2 bg-brand-600 hover:bg-brand-500 text-white px-4 py-2.5 rounded-lg shadow-lg shadow-brand-500/20 text-sm font-semibold transition-all"
        >
          <UserPlus className="w-4 h-4" />
          Register Member
        </button>
      </div>

      {/* Main Content Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

        {/* Left Side: Members Table list */}
        <div className="lg:col-span-2 p-6 rounded-xl glass border border-slate-800 space-y-4">
          <div className="relative">
            <span className="absolute inset-y-0 left-0 flex items-center pl-3 text-slate-500">
              <Search className="w-4 h-4" />
            </span>
            <input
              type="text"
              placeholder="Search by name or WhatsApp number..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 pl-10 pr-4 py-2.5 rounded-lg text-sm text-slate-200 outline-none placeholder-slate-600"
            />
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 font-medium">
                  <th className="pb-3">Name</th>
                  <th className="pb-3">Phone (WhatsApp)</th>
                  <th className="pb-3">KYC Status</th>
                  <th className="pb-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/50">
                {loading ? (
                  <tr>
                    <td colSpan="4" className="py-8 text-center text-slate-500">
                      <Loader className="w-6 h-6 animate-spin mx-auto mb-2" /> Loading Registry...
                    </td>
                  </tr>
                ) : filteredMembers.length === 0 ? (
                  <tr>
                    <td colSpan="4" className="py-8 text-center text-slate-500">No members found.</td>
                  </tr>
                ) : filteredMembers.map(m => (
                  <tr key={m.id} className="hover:bg-slate-800/20 transition-colors">
                    <td className="py-3.5 font-medium text-slate-200">{m.full_name}</td>
                    <td className="py-3.5 text-slate-400">{m.phone_number}</td>
                    <td className="py-3.5">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${m.status === 'APPROVED' ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' :
                          m.status === 'PENDING' ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' :
                            'bg-red-500/10 text-red-400 border border-red-500/20'
                        }`}>
                        {m.status}
                      </span>
                    </td>
                    <td className="py-3.5 text-right">
                      <button
                        onClick={() => setSelectedMember(m)}
                        className="p-1.5 bg-slate-800 hover:bg-slate-700 rounded text-slate-300 hover:text-brand-400 transition-colors"
                        title="View Details"
                      >
                        <Eye className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Right Side: Detailed Details Card */}
        <div>
          {selectedMember ? (
            <div className="p-6 rounded-xl glass border border-slate-800 space-y-6">
              <div className="flex justify-between items-center border-b border-slate-800 pb-4">
                <h3 className="font-bold text-lg text-slate-200">KYC Profile</h3>
                <button
                  onClick={() => setSelectedMember(null)}
                  className="p-1 hover:bg-slate-800 rounded text-slate-500 hover:text-slate-200 transition-colors"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="space-y-4">
                <div>
                  <label className="text-[10px] font-bold uppercase tracking-widest text-slate-500">Full Name</label>
                  <p className="text-sm font-semibold text-slate-200">{selectedMember.full_name}</p>
                </div>
                <div>
                  <label className="text-[10px] font-bold uppercase tracking-widest text-slate-500">Phone</label>
                  <p className="text-sm text-slate-300">{selectedMember.phone_number}</p>
                </div>
                <div>
                  <label className="text-[10px] font-bold uppercase tracking-widest text-slate-500">National ID</label>
                  <p className="text-sm text-slate-300">{selectedMember.kyc?.national_id || 'N/A'}</p>
                </div>
                <div>
                  <label className="text-[10px] font-bold uppercase tracking-widest text-slate-500">Residential Address</label>
                  <p className="text-sm text-slate-300">{selectedMember.kyc?.address || 'N/A'}</p>
                </div>
                {selectedMember.kyc?.document_url && (
                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-widest text-slate-500">KYC Attachment</label>
                    <a
                      href={selectedMember.kyc.document_url}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-2 text-xs text-brand-400 hover:text-brand-300 font-semibold mt-1"
                    >
                      <FileText className="w-4 h-4" /> View Scanned National ID (PDF)
                    </a>
                  </div>
                )}
              </div>

              {/* KYC Decisions Block */}
              {selectedMember.status === 'PENDING' && (
                <div className="pt-4 border-t border-slate-800 space-y-3">
                  <p className="text-xs text-slate-400">Review the attached file before approving membership.</p>
                  <div className="flex gap-2">
                    <button
                      onClick={() => handleVerifyKyc(selectedMember.id, true)}
                      className="flex-1 flex items-center justify-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold py-2.5 rounded-lg transition-all"
                    >
                      <CheckCircle className="w-4 h-4" /> Approve
                    </button>
                    <button
                      onClick={() => handleVerifyKyc(selectedMember.id, false)}
                      className="flex-1 flex items-center justify-center gap-2 bg-red-600/10 hover:bg-red-600/20 border border-red-500/20 text-red-400 text-xs font-semibold py-2.5 rounded-lg transition-all"
                    >
                      <XCircle className="w-4 h-4" /> Reject
                    </button>
                  </div>
                </div>
              )}

              {/* Actions Box for Approved Members */}
              {selectedMember.status === 'APPROVED' && (
                <div className="pt-4 border-t border-slate-800 space-y-3">
                  <label className="text-[10px] font-bold uppercase tracking-widest text-slate-500 block">Actions</label>
                  <button
                    onClick={() => setShowStkModal(true)}
                    className="w-full flex items-center justify-center gap-2 bg-brand-600 hover:bg-brand-500 text-white text-xs font-semibold py-2.5 rounded-lg transition-all"
                  >
                    <Send className="w-4 h-4" /> Send M-Pesa STK Push
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="p-6 rounded-xl glass border border-slate-800 border-dashed text-center py-16 text-slate-500">
              <Users className="w-10 h-10 mx-auto text-slate-700 mb-3" />
              <p className="text-sm">Select a member to view their KYC document, verify details, and perform operations.</p>
            </div>
          )}
        </div>
      </div>

      {/* Pop-up Modal: Register New Member */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="w-full max-w-lg bg-slate-900 border border-slate-800 p-8 rounded-2xl shadow-2xl relative">
            <button
              onClick={() => setShowModal(false)}
              className="absolute top-4 right-4 text-slate-500 hover:text-slate-200"
            >
              <X className="w-5 h-5" />
            </button>
            <h3 className="text-xl font-bold text-white mb-6">Register Sacco Member</h3>

            <form onSubmit={handleRegister} className="space-y-4">
              <div>
                <label className="block text-xs text-slate-400 font-semibold uppercase mb-1">Full Name</label>
                <input
                  type="text" required value={name} onChange={e => setName(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 rounded-lg p-2.5 text-sm text-slate-200 outline-none"
                  placeholder="E.g. John Doe Mwangi"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 font-semibold uppercase mb-1">Phone Number (WhatsApp)</label>
                <input
                  type="text" required value={phone} onChange={e => setPhone(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 rounded-lg p-2.5 text-sm text-slate-200 outline-none"
                  placeholder="E.g. +254712345678"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs text-slate-400 font-semibold uppercase mb-1">National ID</label>
                  <input
                    type="text" required value={nationalId} onChange={e => setNationalId(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 rounded-lg p-2.5 text-sm text-slate-200 outline-none"
                    placeholder="E.g. 36789012"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 font-semibold uppercase mb-1">Address</label>
                  <input
                    type="text" value={address} onChange={e => setAddress(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 rounded-lg p-2.5 text-sm text-slate-200 outline-none"
                    placeholder="E.g. Nairobi, Westlands"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs text-slate-400 font-semibold uppercase mb-1">KYC File Link (PDF/Image)</label>
                <input
                  type="text" value={docUrl} onChange={e => setDocUrl(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 rounded-lg p-2.5 text-sm text-slate-200 outline-none"
                  placeholder="E.g. https://storage.com/id.pdf"
                />
              </div>

              <button
                type="submit" disabled={submitting}
                className="w-full bg-brand-600 hover:bg-brand-500 text-white font-semibold py-3 rounded-lg shadow-lg shadow-brand-500/20 mt-4 transition-all"
              >
                {submitting ? <Loader className="w-5 h-5 animate-spin mx-auto" /> : 'Create Registry & KYC Entry'}
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Pop-up Modal: Trigger STK Push */}
      {showStkModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="w-full max-w-sm bg-slate-900 border border-slate-800 p-8 rounded-2xl shadow-2xl relative animate-fadeIn">
            <button
              onClick={() => setShowStkModal(false)}
              className="absolute top-4 right-4 text-slate-500 hover:text-slate-200"
            >
              <X className="w-5 h-5" />
            </button>
            <h3 className="text-lg font-bold text-white mb-2">Request M-Pesa Deposit</h3>
            <p className="text-xs text-slate-500 mb-6">Triggers an STK pin prompt to {selectedMember?.full_name}'s mobile device.</p>

            <form onSubmit={handleStkPush} className="space-y-4">
              <div>
                <label className="block text-xs text-slate-400 font-semibold uppercase mb-1">Deposit Amount (KES)</label>
                <input
                  type="number" required min="10" value={stkAmount} onChange={e => setStkAmount(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 rounded-lg p-2.5 text-sm text-slate-200 outline-none"
                  placeholder="E.g. 1000"
                />
              </div>
              <button
                type="submit" disabled={stkLoading}
                className="w-full bg-emerald-600 hover:bg-emerald-500 text-white font-semibold py-2.5 rounded-lg shadow-lg shadow-emerald-500/20 transition-all"
              >
                {stkLoading ? <Loader className="w-5 h-5 animate-spin mx-auto" /> : 'Prompt STK Payment PIN'}
              </button>
            </form>
          </div>
        </div>
      )}

    </div>
  );
}
