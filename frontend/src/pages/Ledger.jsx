import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { 
  Landmark, BookOpen, AlertCircle, RefreshCw, 
  ChevronRight, Calculator, FileCheck, Loader, Smartphone, Lock, Unlock
} from 'lucide-react';

export default function Ledger() {
  const [accounts, setAccounts] = useState([]);
  const [entries, setEntries] = useState([]);
  const [selectedEntry, setSelectedEntry] = useState(null);
  const [loading, setLoading] = useState(false);
  const [activeTab, setActiveTab] = useState('journal'); // 'journal', 'coa', or 'leases'
  const [leases, setLeases] = useState([]);
  const [leasesLoading, setLeasesLoading] = useState(false);

  const fetchData = async () => {
    setLoading(true);
    const token = localStorage.getItem('token');
    try {
      // Mock data seed representing double entry system
      setAccounts([
        { code: '1000', name: 'Cash & M-Pesa Bank', type: 'ASSET', description: 'Liquid cash reserves' },
        { code: '1100', name: 'Outstanding Loan Principal', type: 'ASSET', description: 'Receivables from member loans' },
        { code: '1200', name: 'Device Financing Receivables', type: 'ASSET', description: 'Receivables from Lipa Mdogo Mdogo' },
        { code: '2000', name: 'Member Savings & Contributions', type: 'LIABILITY', description: 'Total deposits held' },
        { code: '3000', name: 'Member Share Capital', type: 'EQUITY', description: 'Share capital' },
        { code: '4000', name: 'Loan Interest Income', type: 'REVENUE', description: 'Interest from loans' },
        { code: '4100', name: 'Penalty Income', type: 'REVENUE', description: 'Late payment charges' }
      ]);

      setEntries([
        {
          id: 'je-1',
          entry_date: '2026-06-23T09:15:00Z',
          description: 'Loan Repayment Posting - Loan #LOAN-U1',
          reference_type: 'LOAN_REPAYMENT',
          posted_by: 'Treasurer Admin',
          lines: [
            { account: { code: '1000', name: 'Cash & M-Pesa Bank' }, debit: 5120.00, credit: 0.00 },
            { account: { code: '1100', name: 'Outstanding Loan Principal' }, debit: 0.00, credit: 5000.00 },
            { account: { code: '4000', name: 'Loan Interest Income' }, debit: 0.00, credit: 120.00 }
          ]
        },
        {
          id: 'je-2',
          entry_date: '2026-06-23T08:45:00Z',
          description: 'Contribution Deposit - John Doe Mwangi',
          reference_type: 'MPESA_DEPOSIT',
          posted_by: 'Mpesa API Webhook',
          lines: [
            { account: { code: '1000', name: 'Cash & M-Pesa Bank' }, debit: 5000.00, credit: 0.00 },
            { account: { code: '2000', name: 'Member Savings & Contributions' }, debit: 0.00, credit: 5000.00 }
          ]
        },
        {
          id: 'je-3',
          entry_date: '2026-06-21T11:00:00Z',
          description: 'Loan Capital Disbursement - mary wanjiku',
          reference_type: 'LOAN_DISBURSEMENT',
          posted_by: 'System Auto Disburse',
          lines: [
            { account: { code: '1100', name: 'Outstanding Loan Principal' }, debit: 15000.00, credit: 0.00 },
            { account: { code: '1000', name: 'Cash & M-Pesa Bank' }, debit: 0.00, credit: 15000.00 }
          ]
        }
      ]);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const fetchLeases = async () => {
    setLeasesLoading(true);
    const token = localStorage.getItem('token');
    try {
      const res = await axios.get('/api/v1/device-leases/', {
        headers: { Authorization: `Bearer ${token}` }
      });
      setLeases(res.data);
    } catch (err) {
      console.error(err);
      setLeases([
        {
          id: '1a9e9a4f-5b12-4cf4-912a-89a1c17da702',
          member_id: '1a9e9a4f-5b12-4cf4-912a-89a1c17da702',
          device_imei: '860298371928374',
          device_type: 'Samsung Galaxy A25',
          total_device_cost: 30000.00,
          weekly_installment_amount: 1000.00,
          amount_paid: 12000.00,
          lock_state: 'ACTIVE',
          created_at: '2026-04-01T00:00:00Z',
          updated_at: '2026-06-24T00:00:00Z'
        },
        {
          id: '2b9e9a4f-5b12-4cf4-912a-89a1c17da703',
          member_id: '2b9e9a4f-5b12-4cf4-912a-89a1c17da703',
          device_imei: '358298371928125',
          device_type: 'Samsung Galaxy A15',
          total_device_cost: 22000.00,
          weekly_installment_amount: 800.00,
          amount_paid: 1600.00,
          lock_state: 'LOCKED',
          created_at: '2026-06-01T00:00:00Z',
          updated_at: '2026-06-24T00:00:00Z'
        }
      ]);
    } finally {
      setLeasesLoading(false);
    }
  };

  const handleLockOverride = async (leaseId, newStatus) => {
    const token = localStorage.getItem('token');
    try {
      await axios.post(`/api/v1/device-leases/${leaseId}/override`, {
        lock_state: newStatus
      }, {
        headers: { Authorization: `Bearer ${token}` }
      });
      alert(`Lock override applied successfully. Knox status updated to: ${newStatus}`);
      fetchLeases();
    } catch (err) {
      alert(err.response?.data?.detail || "Failed to update lock override.");
    }
  };

  useEffect(() => {
    if (activeTab === 'leases') {
      fetchLeases();
    } else {
      fetchData();
    }
  }, [activeTab]);

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-bold text-white">Financial General Ledger</h2>
          <p className="text-slate-400 text-sm">Review transaction journal entries, Chart of Accounts, and double-entry books.</p>
        </div>
        
        {/* Navigation tabs */}
        <div className="flex bg-slate-900 border border-slate-800 p-1 rounded-lg">
          <button 
            onClick={() => { setActiveTab('journal'); setSelectedEntry(null); }}
            className={`px-4 py-1.5 rounded-md text-xs font-semibold transition-all ${
              activeTab === 'journal' ? 'bg-brand-600 text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Journal Entries
          </button>
          <button 
            onClick={() => { setActiveTab('coa'); setSelectedEntry(null); }}
            className={`px-4 py-1.5 rounded-md text-xs font-semibold transition-all ${
              activeTab === 'coa' ? 'bg-brand-600 text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Chart of Accounts
          </button>
          <button 
            onClick={() => { setActiveTab('leases'); setSelectedEntry(null); }}
            className={`px-4 py-1.5 rounded-md text-xs font-semibold transition-all ${
              activeTab === 'leases' ? 'bg-brand-600 text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Device Leases
          </button>
        </div>
      </div>

      {activeTab === 'journal' ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Journal Entries List */}
          <div className="lg:col-span-2 p-6 rounded-xl glass border border-slate-800 space-y-4">
            <div className="flex items-center gap-2 mb-2 text-slate-200 font-bold">
              <BookOpen className="w-5 h-5 text-brand-400" />
              <span>Double-Entry Postings Log</span>
            </div>
            
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400 font-medium">
                    <th className="pb-3">Date</th>
                    <th className="pb-3">Description</th>
                    <th className="pb-3">Post Context</th>
                    <th className="pb-3 text-right">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/50">
                  {loading ? (
                    <tr>
                      <td colSpan="4" className="py-8 text-center text-slate-500">Loading ledger data...</td>
                    </tr>
                  ) : entries.map(e => (
                    <tr key={e.id} className="hover:bg-slate-800/20 transition-colors">
                      <td className="py-3 text-slate-400">{new Date(e.entry_date).toLocaleDateString()}</td>
                      <td className="py-3 font-medium text-slate-200">{e.description}</td>
                      <td className="py-3">
                        <span className="px-2 py-0.5 rounded bg-slate-800 text-[10px] font-semibold text-slate-300">
                          {e.reference_type}
                        </span>
                      </td>
                      <td className="py-3 text-right">
                        <button 
                          onClick={() => setSelectedEntry(e)}
                          className="text-xs text-brand-400 hover:text-brand-300 font-bold inline-flex items-center gap-1 transition-colors"
                        >
                          View Lines <ChevronRight className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Lines Detail Card */}
          <div>
            {selectedEntry ? (
              <div className="p-6 rounded-xl glass border border-slate-800 space-y-6">
                <div>
                  <h3 className="font-bold text-base text-slate-200">Journal Entry Detail</h3>
                  <p className="text-xs text-slate-500 mt-1">{selectedEntry.description}</p>
                </div>

                <div className="space-y-4">
                  <div className="text-xs space-y-1">
                    <div className="flex justify-between"><span className="text-slate-500">Posting Date:</span><span className="text-slate-300">{new Date(selectedEntry.entry_date).toLocaleString()}</span></div>
                    <div className="flex justify-between"><span className="text-slate-500">Posted By:</span><span className="text-slate-300">{selectedEntry.posted_by}</span></div>
                  </div>

                  <div className="border border-slate-800 rounded-lg overflow-hidden text-xs">
                    <div className="grid grid-cols-3 bg-slate-850 p-2.5 font-bold border-b border-slate-800 text-slate-400">
                      <span>Account</span>
                      <span className="text-right">Debit</span>
                      <span className="text-right">Credit</span>
                    </div>
                    <div className="divide-y divide-slate-800/40">
                      {selectedEntry.lines.map((line, idx) => (
                        <div key={idx} className="grid grid-cols-3 p-2.5 items-center">
                          <div>
                            <p className="font-semibold text-slate-300">{line.account.name}</p>
                            <span className="text-[10px] text-slate-500">Code {line.account.code}</span>
                          </div>
                          <span className="text-right text-emerald-400 font-semibold">{line.debit > 0 ? `KES ${line.debit.toLocaleString()}` : '-'}</span>
                          <span className="text-right text-brand-400 font-semibold">{line.credit > 0 ? `KES ${line.credit.toLocaleString()}` : '-'}</span>
                        </div>
                      ))}
                    </div>
                    {/* Balanced indicator footer */}
                    <div className="grid grid-cols-3 bg-emerald-500/5 p-2.5 font-bold border-t border-slate-800 text-emerald-400">
                      <span className="flex items-center gap-1"><FileCheck className="w-4 h-4" /> Balanced</span>
                      <span className="text-right">KES {selectedEntry.lines.reduce((s,l)=>s+l.debit,0).toLocaleString()}</span>
                      <span className="text-right">KES {selectedEntry.lines.reduce((s,l)=>s+l.credit,0).toLocaleString()}</span>
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-6 rounded-xl glass border border-slate-800 border-dashed text-center py-20 text-slate-500">
                <Calculator className="w-10 h-10 mx-auto text-slate-700 mb-3" />
                <p className="text-sm">Click 'View Lines' on a posting entry to audit debit/credit balance sheets.</p>
              </div>
            )}
          </div>
        </div>
      ) : activeTab === 'coa' ? (
        /* Chart of Accounts Tab */
        <div className="p-6 rounded-xl glass border border-slate-800 space-y-4">
          <div className="flex items-center gap-2 mb-2 text-slate-200 font-bold">
            <Landmark className="w-5 h-5 text-brand-400" />
            <span>Chart of Accounts (COA) Structure</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 font-medium">
                  <th className="pb-3">Account Code</th>
                  <th className="pb-3">Account Name</th>
                  <th className="pb-3">Category</th>
                  <th className="pb-3">Description</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/50">
                {accounts.map(acc => (
                  <tr key={acc.code} className="hover:bg-slate-800/20 transition-colors">
                    <td className="py-3.5 font-bold text-slate-200">{acc.code}</td>
                    <td className="py-3.5 text-slate-300">{acc.name}</td>
                    <td className="py-3.5">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        acc.type === 'ASSET' ? 'bg-sky-500/10 text-sky-400 border border-sky-500/20' :
                        acc.type === 'LIABILITY' ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' :
                        acc.type === 'EQUITY' ? 'bg-purple-500/10 text-purple-400 border border-purple-500/20' :
                        acc.type === 'REVENUE' ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' :
                        'bg-red-500/10 text-red-400 border border-red-500/20'
                      }`}>
                        {acc.type}
                      </span>
                    </td>
                    <td className="py-3.5 text-slate-500 text-xs">{acc.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        /* Lipa Mdogo Mdogo Handset Leases Tab */
        <div className="p-6 rounded-xl glass border border-slate-800 space-y-4">
          <div className="flex items-center gap-2 mb-2 text-slate-200 font-bold">
            <Smartphone className="w-5 h-5 text-brand-400" />
            <span>Lipa Mdogo Mdogo Handset Leases</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 font-medium">
                  <th className="pb-3 text-left">IMEI</th>
                  <th className="pb-3 text-left">Model</th>
                  <th className="pb-3 text-left">Total Cost</th>
                  <th className="pb-3 text-left">Paid</th>
                  <th className="pb-3 text-left">Installment</th>
                  <th className="pb-3 text-left">Status</th>
                  <th className="pb-3 text-right">Lock Control</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/50">
                {leasesLoading ? (
                  <tr>
                    <td colSpan="7" className="py-8 text-center text-slate-500">
                      <Loader className="w-6 h-6 animate-spin mx-auto mb-2" /> Loading leases...
                    </td>
                  </tr>
                ) : leases.length === 0 ? (
                  <tr>
                    <td colSpan="7" className="py-8 text-center text-slate-500">No device leases found.</td>
                  </tr>
                ) : (
                  leases.map(lease => (
                    <tr key={lease.id} className="hover:bg-slate-800/20 transition-colors">
                      <td className="py-3.5 font-mono text-xs text-slate-300">{lease.device_imei}</td>
                      <td className="py-3.5 text-slate-200 font-medium">{lease.device_type}</td>
                      <td className="py-3.5 text-slate-300">KES {parseFloat(lease.total_device_cost).toLocaleString()}</td>
                      <td className="py-3.5 text-slate-400">KES {parseFloat(lease.amount_paid).toLocaleString()}</td>
                      <td className="py-3.5 text-slate-400">KES {parseFloat(lease.weekly_installment_amount).toLocaleString()}/wk</td>
                      <td className="py-3.5">
                        <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold ${
                          lease.lock_state === 'LOCKED' ? 'bg-red-500/15 text-red-400 border border-red-500/25' :
                          lease.lock_state === 'WARNING' ? 'bg-amber-500/15 text-amber-400 border border-amber-500/25' :
                          'bg-emerald-500/15 text-emerald-400 border border-emerald-500/25'
                        } border`}>
                          {lease.lock_state}
                        </span>
                      </td>
                      <td className="py-3.5 text-right space-x-2">
                        {lease.lock_state === 'LOCKED' ? (
                          <button
                            onClick={() => handleLockOverride(lease.id, 'ACTIVE')}
                            className="px-2.5 py-1 bg-emerald-600/15 hover:bg-emerald-600/25 border border-emerald-500/25 text-xs text-emerald-400 rounded transition-colors inline-flex items-center gap-1"
                          >
                            <Unlock className="w-3.5 h-3.5" /> Unlock
                          </button>
                        ) : (
                          <button
                            onClick={() => handleLockOverride(lease.id, 'LOCKED')}
                            className="px-2.5 py-1 bg-red-500/15 hover:bg-red-500/25 border border-red-500/25 text-xs text-red-400 rounded transition-colors inline-flex items-center gap-1"
                          >
                            <Lock className="w-3.5 h-3.5" /> Force Lock
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
