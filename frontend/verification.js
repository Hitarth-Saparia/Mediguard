/* verification.js - Doctor & Pharmacy License Verification UI (Day 6) */
(function () {
  'use strict';

  function _esc(str) {
    return typeof window.escapeHtml === 'function'
      ? window.escapeHtml(str)
      : String(str == null ? '' : str)
          .replace(/&/g, '&amp;')
          .replace(/</g, '&lt;')
          .replace(/>/g, '&gt;')
          .replace(/"/g, '&quot;');
  }

  function _ensureModal() {
    let modal = document.getElementById('licenseVerificationModal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'licenseVerificationModal';
    modal.className = 'modal-backdrop';
    modal.onclick = (e) => {
      if (e.target === modal) modal.classList.remove('open');
    };
    modal.innerHTML = `
      <div class="modal modal-lg">
        <div class="modal-header">
          <h3 id="verifModalTitle">License Verification</h3>
          <button class="modal-close" onclick="document.getElementById('licenseVerificationModal').classList.remove('open')">✕</button>
        </div>
        <div class="modal-body" id="verifModalBody">Loading...</div>
      </div>`;
    document.body.appendChild(modal);
    return modal;
  }

  async function openVerificationModal() {
    const modal = _ensureModal();
    const title = document.getElementById('verifModalTitle');
    const body = document.getElementById('verifModalBody');
    modal.classList.add('open');

    const role = (window.currentUser && window.currentUser.role || '').toLowerCase();
    if (role === 'admin') {
      title.textContent = 'Admin — Doctor & Pharmacy Verifications';
      body.innerHTML = '<p style="color:#64748b;">Loading pending requests...</p>';
      await loadAdminVerifications();
      return;
    }

    title.textContent = 'Submit License for Verification';
    body.innerHTML = `
      <div id="verifCurrentStatus" style="margin-bottom:1rem;font-size:0.88rem;color:#475569;">Checking status...</div>
      <div class="form-group">
        <label>Medical / Pharmacy License Number</label>
        <input type="text" id="verifLicenseNo" class="form-input" placeholder="e.g., NMC-123456 or PH-98765" />
      </div>
      <div class="form-group">
        <label>Clinic / Hospital / Pharmacy Name</label>
        <input type="text" id="verifOrgName" class="form-input" placeholder="e.g., MediCare Pharmacy, Pune" />
      </div>
      <div class="form-group">
        <label>Document Proof URL (optional)</label>
        <input type="url" id="verifDocUrl" class="form-input" placeholder="https://..." />
      </div>
      <button class="btn-blue w-full" id="verifSubmitBtn" onclick="submitLicenseVerification()">Submit for Admin Review</button>
    `;

    try {
      const data = await window.api('GET', '/verification/me');
      const statusEl = document.getElementById('verifCurrentStatus');
      if (statusEl) {
        const badgeColor = data.status === 'verified' ? '#16a34a' : data.status === 'rejected' ? '#dc2626' : '#d97706';
        statusEl.innerHTML = `Current status: <strong style="color:${badgeColor};text-transform:uppercase;">${_esc(data.status)}</strong>` +
          (data.verification && data.verification.admin_notes ? `<br/><small>Note: ${_esc(data.verification.admin_notes)}</small>` : '');
      }
      if (data.verification) {
        const l = document.getElementById('verifLicenseNo');
        const o = document.getElementById('verifOrgName');
        const d = document.getElementById('verifDocUrl');
        if (l) l.value = data.verification.license_number || '';
        if (o) o.value = data.verification.organization_name || '';
        if (d) d.value = data.verification.document_url || '';
      }
    } catch (err) {
      const statusEl = document.getElementById('verifCurrentStatus');
      if (statusEl) statusEl.textContent = 'Sign in as a Doctor or Pharmacist to view verification status.';
    }
  }

  async function submitLicenseVerification() {
    const license_number = (document.getElementById('verifLicenseNo')?.value || '').trim();
    const organization_name = (document.getElementById('verifOrgName')?.value || '').trim();
    const document_url = (document.getElementById('verifDocUrl')?.value || '').trim();
    const btn = document.getElementById('verifSubmitBtn');
    if (license_number.length < 4) {
      if (window.showToast) window.showToast('Enter a valid license number (at least 4 characters).', 'error');
      return;
    }
    if (btn) { btn.disabled = true; btn.textContent = 'Submitting...'; }
    try {
      const res = await window.api('POST', '/verification/submit', { license_number, organization_name, document_url });
      if (window.showToast) window.showToast(res.message || 'Submitted for verification', 'success');
      await openVerificationModal();
    } catch (err) {
      if (window.showToast) window.showToast(err.message || 'Submission failed', 'error');
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = 'Submit for Admin Review'; }
    }
  }

  async function loadAdminVerifications() {
    const body = document.getElementById('verifModalBody');
    if (!body) return;
    try {
      const data = await window.api('GET', '/admin/verifications');
      const items = data.verifications || [];
      if (!items.length) {
        body.innerHTML = '<p style="text-align:center;color:#64748b;padding:1.5rem 0;">No verification requests yet.</p>';
        return;
      }
      body.innerHTML = items.map((v) => `
        <div style="border:1px solid #e2e8f0;border-radius:0.75rem;padding:0.9rem;margin-bottom:0.75rem;display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap;">
          <div>
            <strong>${_esc(v.user_name || 'User #' + v.user_id)}</strong>
            <span style="font-size:0.78rem;color:#64748b;text-transform:uppercase;margin-left:0.4rem;">${_esc(v.role)}</span>
            <div style="font-size:0.84rem;color:#334155;">License: <strong>${_esc(v.license_number)}</strong>${v.organization_name ? ' · ' + _esc(v.organization_name) : ''}</div>
            <div style="font-size:0.78rem;color:#64748b;">Status: <strong>${_esc(v.status)}</strong></div>
          </div>
          <div style="display:flex;gap:0.5rem;">
            <button class="btn-sm btn-sm-green" onclick="reviewVerification(${v.id}, 'verified')">Approve</button>
            <button class="btn-sm btn-sm-red" onclick="reviewVerification(${v.id}, 'rejected')">Reject</button>
          </div>
        </div>
      `).join('');
    } catch (err) {
      body.innerHTML = `<p style="color:#dc2626;">${_esc(err.message || 'Failed to load requests')}</p>`;
    }
  }

  async function reviewVerification(id, status) {
    try {
      await window.api('PATCH', `/admin/verifications/${id}`, { status });
      if (window.showToast) window.showToast(`Verification ${status}`, 'success');
      await loadAdminVerifications();
    } catch (err) {
      if (window.showToast) window.showToast(err.message || 'Update failed', 'error');
    }
  }

  window.openVerificationModal = openVerificationModal;
  window.submitLicenseVerification = submitLicenseVerification;
  window.loadAdminVerifications = loadAdminVerifications;
  window.reviewVerification = reviewVerification;
})();
