import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { 
  FileText, ShieldCheck, ShieldAlert, Award, Loader, CheckCircle, 
  XCircle, Coins, Search, Smartphone, ListCollapse, Plus, X, Eye
} from 'lucide-react';

export default function Loans() {
  const [loans, setLoans] = useState([]);
  const [selectedLoan, setSelectedLoan] = useState(null);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);
  
  // Risk Scoring State
  const [riskData, setRiskData] = useState(null);
  const [riskLoading, setRiskLoading] = useState(false);

  // Repayment State
  const [showRepayModal, setShowRepayModal] = useState(false);
  const [repayAmount, setRepayAmount] = useState('');
  const [repayRef, setRepayRef] = useState('');
  const [repayLoading, setRepayLoading] = useState(false);

  const fetchLoans = async () => {
    setLoading(true);
    const token = localStorage.getItem('token');
    try {
      const res = await axios.get('/api/v1/loans/', {
        headers: { Authorization: `Bearer ${token}` }
      });
      setLoans(res.data);
    } catch (err) {
      console.error(err);
      // No fallback mock data allowed.
      setLoans([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLoans();
  }, []);

  const handleEvaluateRisk = async (loanId) => {
    setRiskLoading(true);
    setRiskData(null);
    const token = localStorage.getItem('token');
    try {
      const res = await axios.post(`/api/v1/loans/${loanId}/evaluate-risk`, {}, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setRiskData(res.data);
    } catch (err) {
      alert("Failed to compute risk score.");
    } finally {
      setRiskLoading(false);
    }
  };

  const handleApprove = async (loanId, approved) => {
    const token = localStorage.getItem('token');
    const statusText = approved ? "APPROVED" : "REJECTED";
    try {
      await axios.post(`/api/v1/loans/${loanId}/approve`, {
        status: statusText,
        risk_score: riskData?.risk_score || "MEDIUM",
        risk_explanation: riskData?.risk_explanation || "Reviewed by loan officer"
      }, {
        headers: { Authorization: `Bearer ${token}` }
      });
      alert(`Loan application set to ${statusText}.`);
      fetchLoans();
      setSelectedLoan(null);
      setRiskData(null);
    } catch (err) {
      alert(err.response?.data?.detail || "Error reviewing loan application.");
    }
  };

  const handleRowApprove = async (loanId, approved) => {
    const token = localStorage.getItem('token');
    const statusText = approved ? "APPROVED" : "REJECTED";
    try {
      await axios.post(`/api/v1/loans/${loanId}/approve`, {
        status: statusText,
        risk_score: "MEDIUM",
        risk_explanation: "Reviewed by loan officer via human-in-the-loop action"
      }, {
        headers: { Authorization: `Bearer ${token}` }
      });
      alert(`Loan application set to ${statusText}.`);
      fetchLoans();
      setSelectedLoan(null);
      setRiskData(null);
    } catch (err) {
      alert(err.response?.data?.detail || "Error reviewing loan application.");
    }
  };

  const [showDisburseModal, setShowDisburseModal] = useState(false);
  const [disburseOverride, setDisburseOverride] = useState(false);
  const [disburseMemo, setDisburseMemo] = useState('');
  const [disburseLoading, setDisburseLoading] = useState(false);
  const [memberEligibility, setMemberEligibility] = useState(null);
  const [eligibilityLoading, setEligibilityLoading] = useState(false);

  const handleRunDisbursement = async (loan) => {
    setEligibilityLoading(true);
    setMemberEligibility(null);
    setDisburseOverride(false);
    setDisburseMemo('');
    setShowDisburseModal(true);
    
    const token = localStorage.getItem('token');
    try {
      const res = await axios.get(`/api/v1/loans/member/${loan.member_id}/eligibility`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setMemberEligibility(res.data);
    } catch (err) {
      console.error(err);
      alert("Failed to fetch member eligibility.");
    } finally {
      setEligibilityLoading(false);
    }
  };

  const executeDisbursal = async (e) => {
    e.preventDefault();
    if (!selectedLoan) return;
    
    setDisburseLoading(true);
    const token = localStorage.getItem('token');
    try {
      const res = await axios.post(`/api/v1/loans/${selectedLoan.id}/disburse`, {
        super_admin_override: disburseOverride,
        override_memo: disburseMemo
      }, {
        headers: { Authorization: `Bearer ${token}` }
      });
      alert(`Loan disbursed successfully! Capital booked in general ledger. Status: ${res.data.status}`);
      setShowDisburseModal(false);
      fetchLoans();
      setSelectedLoan(null);
    } catch (err) {
      alert(err.response?.data?.detail || "Disbursement failed.");
    } finally {
      setDisburseLoading(false);
    }
  };

  const handleRepay = async (e) => {
    e.preventDefault();
    if (!selectedLoan) return;
    setRepayLoading(true);
    const token = localStorage.getItem('token');
    try {
      await axios.post('/api/v1/loans/repay', {
        loan_id: selectedLoan.id,
        amount: parseFloat(repayAmount),
        transaction_reference: repayRef
      }, {
        headers: { Authorization: `Bearer ${token}` }
      });
      alert("Repayment recorded successfully!");
      setShowRepayModal(false);
      setRepayAmount('');
      setRepayRef('');
      fetchLoans();
      setSelectedLoan(null);
    } catch (err) {
      alert(err.response?.data?.detail || "Failed to process loan payment.");
    } finally {
      setRepayLoading(false);
    }
  };

  const filteredLoans = loans.filter(l => 
    l.member?.full_name?.toLowerCase().includes(search.toLowerCase()) ||
    l.id.includes(search)
  );

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div>
        <h2 className="text-2xl font-bold text-white">Loan Management & Risk scoring</h2>
        <p className="text-slate-400 text-sm">Review credit requests, compute AI-based default risks, process disbursements, and ledger repayments.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        
        {/* Left Side: Loans list */}
        <div className="lg:col-span-2 p-6 rounded-xl glass border border-slate-800 space-y-4">
          <div className="relative">
            <span className="absolute inset-y-0 left-0 flex items-center pl-3 text-slate-500">
              <Search className="w-4 h-4" />
            </span>
            <input
              type="text"
              placeholder="Search by borrower name or Loan ID..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 pl-10 pr-4 py-2.5 rounded-lg text-sm text-slate-200 outline-none placeholder-slate-600"
            />
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 font-medium">
                  <th className="pb-3">Borrower</th>
                  <th className="pb-3">Principal</th>
                  <th className="pb-3">Months</th>
                  <th className="pb-3">AI Pre-Qual</th>
                  <th className="pb-3">Status</th>
                  <th className="pb-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/50">
                {loading ? (
                  <tr>
                    <td colSpan="6" className="py-8 text-center text-slate-500">
                      <Loader className="w-6 h-6 animate-spin mx-auto mb-2" /> Loading accounts...
                    </td>
                  </tr>
                ) : filteredLoans.length === 0 ? (
                  <tr>
                    <td colSpan="6" className="py-8 text-center text-slate-500">No loans found.</td>
                  </tr>
                ) : filteredLoans.map(l => (
                  <tr key={l.id} className="hover:bg-slate-800/20 transition-colors">
                    <td className="py-3.5 font-medium text-slate-200">{l.member?.full_name || 'John Doe'}</td>
                    <td className="py-3.5 text-slate-300">KES {l.principal_amount.toLocaleString()}</td>
                    <td className="py-3.5 text-slate-400">{l.duration_months} M</td>
                    <td className="py-3.5">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        l.prequalification_status === 'Qualified' ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' :
                        l.prequalification_status === 'Not Qualified' ? 'bg-rose-500/10 text-rose-400 border border-rose-500/20' :
                        'bg-slate-500/10 text-slate-400 border border-slate-500/20'
                      }`}>
                        {l.prequalification_status || 'Pending'}
                      </span>
                    </td>
                    <td className="py-3.5">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        l.status === 'ACTIVE' ? 'bg-blue-500/10 text-blue-400 border border-blue-500/20' :
                        l.status === 'FULLY_PAID' ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' :
                        l.status === 'OVERDUE' ? 'bg-red-500/10 text-red-400 border border-red-500/20' :
                        l.status === 'APPROVED' ? 'bg-indigo-500/10 text-indigo-400 border border-indigo-500/20' :
                        'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                      }`}>
                        {l.status}
                      </span>
                    </td>
                    <td className="py-3.5 text-right">
                      <div className="flex items-center justify-end gap-2">
                        {l.status === 'PENDING' && (
                          <>
                            <button 
                              onClick={() => handleRowApprove(l.id, true)}
                              className="px-2.5 py-1 bg-emerald-600 hover:bg-emerald-700 text-white rounded text-xs font-bold transition-all shadow-lg hover:shadow-emerald-600/20"
                              title="Approve Loan"
                            >
                              Approve
                            </button>
                            <button 
                              onClick={() => handleRowApprove(l.id, false)}
                              className="px-2.5 py-1 bg-rose-600 hover:bg-rose-700 text-white rounded text-xs font-bold transition-all shadow-lg hover:shadow-rose-600/20"
                              title="Deny Loan"
                            >
                              Deny
                            </button>
                          </>
                        )}
                        <button 
                          onClick={() => { setSelectedLoan(l); setRiskData(null); }}
                          className="p-1.5 bg-slate-800 hover:bg-slate-700 rounded text-slate-300 hover:text-brand-400 transition-colors"
                        >
                          <Eye className="w-4 h-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Right Side: Details and Risk panel */}
        <div>
          {selectedLoan ? (
            <div className="p-6 rounded-xl glass border border-slate-800 space-y-6">
              <div className="flex justify-between items-center border-b border-slate-800 pb-4">
                <div>
                  <h3 className="font-bold text-base text-slate-200">Loan #{selectedLoan.id.toString().substring(0,8).toUpperCase()}</h3>
                  <p className="text-xs text-slate-500">Applicant: {selectedLoan.member?.full_name || 'John Doe'}</p>
                </div>
                <button 
                  onClick={() => setSelectedLoan(null)}
                  className="p-1 hover:bg-slate-800 rounded text-slate-500 hover:text-slate-200 transition-colors"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              {/* Outstanding balances */}
              <div className="grid grid-cols-2 gap-4 p-4 rounded-lg bg-slate-800/40 border border-slate-800/50">
                <div>
                  <span className="text-[10px] text-slate-500 font-bold uppercase tracking-wider block">O/S Principal</span>
                  <span className="text-sm font-bold text-slate-200">KES {selectedLoan.outstanding_principal.toLocaleString()}</span>
                </div>
                <div>
                  <span className="text-[10px] text-slate-500 font-bold uppercase tracking-wider block">O/S Interest</span>
                  <span className="text-sm font-bold text-slate-200">KES {selectedLoan.outstanding_interest.toLocaleString()}</span>
                </div>
              </div>

              {/* Status & Pre-qualification details */}
              <div className="space-y-3">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-500">AI Pre-Qualification:</span>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                    selectedLoan.prequalification_status === 'Qualified' ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' :
                    selectedLoan.prequalification_status === 'Not Qualified' ? 'bg-rose-500/10 text-rose-400 border border-rose-500/20' :
                    'bg-slate-500/10 text-slate-400 border border-slate-500/20'
                  }`}>
                    {selectedLoan.prequalification_status || 'Pending Check'}
                  </span>
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-slate-500">Interest Rate:</span>
                  <span className="text-slate-300 font-medium">1% Monthly Flat</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-slate-500">Due Date:</span>
                  <span className="text-slate-300 font-medium">{selectedLoan.due_date ? new Date(selectedLoan.due_date).toLocaleDateString() : 'Pending Disbursement'}</span>
                </div>
              </div>

              {/* AI Risk Score Block */}
              <div className="p-4 rounded-lg bg-brand-500/5 border border-brand-500/10 space-y-4">
                <div className="flex items-center gap-2">
                  <Award className="w-5 h-5 text-brand-400" />
                  <span className="text-sm font-bold text-slate-200">AI Risk Assessment</span>
                </div>
                
                {riskLoading ? (
                  <div className="text-center py-4">
                    <Loader className="w-5 h-5 animate-spin mx-auto text-brand-400 mb-1" />
                    <span className="text-xs text-slate-500">Evaluating credit risk score...</span>
                  </div>
                ) : riskData ? (
                  <div className="space-y-2">
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-slate-400">Risk Profile:</span>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-black tracking-wider ${
                        riskData.risk_score === 'LOW' ? 'bg-emerald-500/20 text-emerald-400' :
                        riskData.risk_score === 'MEDIUM' ? 'bg-amber-500/20 text-amber-400' :
                        'bg-red-500/20 text-red-400'
                      }`}>
                        {riskData.risk_score}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed italic">"{riskData.risk_explanation}"</p>
                  </div>
                ) : (
                  <div className="space-y-3">
                    <p className="text-xs text-slate-500">Calculate default risk factors (consistency, durational tenure, and outstanding credit exposure) before processing approval.</p>
                    <button 
                      onClick={() => handleEvaluateRisk(selectedLoan.id)}
                      className="w-full bg-slate-800 hover:bg-slate-700 text-xs font-semibold py-2 rounded-lg text-slate-300 transition-colors"
                    >
                      Run Risk Assessment Engine
                    </button>
                  </div>
                )}
              </div>

              {/* Action Buttons depending on Loan status */}
              <div className="pt-4 border-t border-slate-800 space-y-2.5">
                {selectedLoan.status === 'PENDING' && (
                  <div className="flex gap-2">
                    <button 
                      onClick={() => handleApprove(selectedLoan.id, true)}
                      className="flex-1 bg-brand-600 hover:bg-brand-500 text-xs font-bold py-2.5 rounded-lg text-white transition-colors"
                    >
                      Approve Request
                    </button>
                    <button 
                      onClick={() => handleApprove(selectedLoan.id, false)}
                      className="flex-1 bg-red-600/10 hover:bg-red-600/20 border border-red-500/25 text-xs font-bold py-2.5 rounded-lg text-red-400 transition-colors"
                    >
                      Reject
                    </button>
                  </div>
                )}

                {selectedLoan.status === 'APPROVED' && (
                  <button 
                    onClick={() => handleRunDisbursement(selectedLoan)}
                    className="w-full bg-emerald-600 hover:bg-emerald-500 text-xs font-bold py-2.5 rounded-lg text-white transition-colors"
                  >
                    Disburse Funds & Book Ledger
                  </button>
                )}

                {(selectedLoan.status === 'ACTIVE' || selectedLoan.status === 'OVERDUE') && (
                  <button 
                    onClick={() => setShowRepayModal(true)}
                    className="w-full flex items-center justify-center gap-2 bg-brand-600 hover:bg-brand-500 text-xs font-bold py-2.5 rounded-lg text-white transition-colors"
                  >
                    <Coins className="w-4 h-4" /> Record Repayment Transaction
                  </button>
                )}
              </div>
            </div>
          ) : (
            <div className="p-6 rounded-xl glass border border-slate-800 border-dashed text-center py-16 text-slate-500">
              <FileText className="w-10 h-10 mx-auto text-slate-700 mb-3" />
              <p className="text-sm">Select a loan account to inspect debt breakdowns, trigger AI credit audits, and execute payment journals.</p>
            </div>
          )}
        </div>
      </div>

      {/* Pop-up Modal: Record Repayment */}
      {showRepayModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="w-full max-w-sm bg-slate-900 border border-slate-800 p-8 rounded-2xl shadow-2xl relative">
            <button 
              onClick={() => setShowRepayModal(false)}
              className="absolute top-4 right-4 text-slate-500 hover:text-slate-200"
            >
              <X className="w-5 h-5" />
            </button>
            <h3 className="text-lg font-bold text-white mb-2">Record Repayment</h3>
            <p className="text-xs text-slate-500 mb-6">Manually post a loan repayment. Payment splits will be computed automatically.</p>
            
            <form onSubmit={handleRepay} className="space-y-4">
              <div>
                <label className="block text-xs text-slate-400 font-semibold uppercase mb-1">Repayment Amount (KES)</label>
                <input 
                  type="number" required min="1" value={repayAmount} onChange={e => setRepayAmount(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 rounded-lg p-2.5 text-sm text-slate-200 outline-none"
                  placeholder="E.g. 5000"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 font-semibold uppercase mb-1">Transaction Receipt Reference</label>
                <input 
                  type="text" required value={repayRef} onChange={e => setRepayRef(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 rounded-lg p-2.5 text-sm text-slate-200 outline-none"
                  placeholder="E.g. MPESA-QW12839487"
                />
              </div>
              <button 
                type="submit" disabled={repayLoading}
                className="w-full bg-emerald-600 hover:bg-emerald-500 text-white font-semibold py-2.5 rounded-lg shadow-lg shadow-emerald-500/20 transition-all"
              >
                {repayLoading ? <Loader className="w-5 h-5 animate-spin mx-auto" /> : 'Confirm Payment & Adjust Ledgers'}
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Pop-up Modal: Disburse Loan */}
      {showDisburseModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="w-full max-w-md bg-slate-900 border border-slate-800 p-8 rounded-2xl shadow-2xl relative">
            <button 
              onClick={() => setShowDisburseModal(false)}
              className="absolute top-4 right-4 text-slate-500 hover:text-slate-200"
            >
              <X className="w-5 h-5" />
            </button>
            <h3 className="text-lg font-bold text-white mb-2">Process Loan Disbursal</h3>
            <p className="text-xs text-slate-500 mb-4">Validate welfare Sacco financial criteria and disburse capital.</p>

            {eligibilityLoading ? (
              <div className="text-center py-6">
                <Loader className="w-6 h-6 animate-spin mx-auto text-brand-400 mb-2" />
                <span className="text-xs text-slate-400">Verifying member eligibility...</span>
              </div>
            ) : memberEligibility ? (
              <div className="space-y-4">
                <div className="p-4 rounded-lg bg-slate-950 border border-slate-850 space-y-2 text-xs">
                  <div className="flex justify-between">
                    <span className="text-slate-400">Savings Balance:</span>
                    <span className="font-semibold text-slate-200">KES {parseFloat(memberEligibility.savings_balance).toLocaleString()}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">3x Savings Limit:</span>
                    <span className="font-semibold text-brand-400">KES {parseFloat(memberEligibility.max_loan_limit).toLocaleString()}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Requested Principal:</span>
                    <span className="font-semibold text-slate-200">KES {parseFloat(selectedLoan.principal_amount).toLocaleString()}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Arrears/Overdue balance:</span>
                    <span className={`font-semibold ${memberEligibility.has_overdue_loans ? 'text-red-400' : 'text-slate-300'}`}>
                      KES {parseFloat(memberEligibility.arrears_amount).toLocaleString()}
                    </span>
                  </div>
                  <div className="flex justify-between border-t border-slate-850 pt-2 mt-2">
                    <span className="text-slate-400">Status Eligibility:</span>
                    <span className={`font-bold ${memberEligibility.eligible ? 'text-emerald-400' : 'text-red-400'}`}>
                      {memberEligibility.eligible ? 'APPROVED FOR DISBURSAL' : 'CRITERIA VIOLATION'}
                    </span>
                  </div>
                </div>

                {!memberEligibility.eligible && (
                  <div className="p-3 bg-red-500/10 border border-red-500/20 text-red-400 rounded-lg text-xs space-y-1.5">
                    <p className="font-bold flex items-center gap-1.5">
                      <ShieldAlert className="w-4 h-4" /> Policy Rule Violation
                    </p>
                    <ul className="list-disc pl-4 space-y-0.5">
                      {memberEligibility.reasons.map((r, i) => <li key={i}>{r}</li>)}
                    </ul>

                    {/* Super Admin Override Toggle */}
                    <div className="pt-3 border-t border-red-500/20 flex items-center justify-between">
                      <label className="text-xs text-slate-300 font-semibold cursor-pointer" htmlFor="override-toggle">
                        Apply Super Admin Override?
                      </label>
                      <input 
                        id="override-toggle"
                        type="checkbox"
                        checked={disburseOverride}
                        onChange={(e) => setDisburseOverride(e.target.checked)}
                        className="w-4 h-4 text-brand-600 border-slate-700 bg-slate-850 focus:ring-brand-500 rounded"
                      />
                    </div>
                  </div>
                )}

                <form onSubmit={executeDisbursal} className="space-y-4 pt-2">
                  {disburseOverride && (
                    <div>
                      <label className="block text-xs text-slate-400 font-semibold uppercase mb-1">
                        Override Justification Memo (Mandatory)
                      </label>
                      <textarea
                        required
                        value={disburseMemo}
                        onChange={(e) => setDisburseMemo(e.target.value)}
                        placeholder="E.g., Special approval by chairperson due to medical emergency..."
                        className="w-full bg-slate-950 border border-slate-800 focus:border-brand-500 rounded-lg p-2.5 text-xs text-slate-200 outline-none h-20 resize-none"
                      />
                    </div>
                  )}

                  <button 
                    type="submit" 
                    disabled={disburseLoading || (!memberEligibility.eligible && !disburseOverride)}
                    className={`w-full py-2.5 rounded-lg text-xs font-bold text-white shadow-lg transition-all ${
                      (!memberEligibility.eligible && !disburseOverride) 
                        ? 'bg-slate-800 text-slate-500 cursor-not-allowed border border-slate-850'
                        : 'bg-emerald-600 hover:bg-emerald-500 shadow-emerald-500/20'
                    }`}
                  >
                    {disburseLoading ? <Loader className="w-5 h-5 animate-spin mx-auto" /> : 'Confirm M-Pesa B2C Disbursal'}
                  </button>
                </form>
              </div>
            ) : null}
          </div>
        </div>
      )}

    </div>
  );
}

// Inline helper to resolve function strings
function str(val) {
  return String(val);
}
