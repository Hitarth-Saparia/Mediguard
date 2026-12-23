/* payments.js - Razorpay Checkout & Demo Mode Payment Helper (Day 8) */
(function () {
  'use strict';

  function _loadRazorpayScript() {
    return new Promise((resolve, reject) => {
      if (window.Razorpay) return resolve();
      const s = document.createElement('script');
      s.src = 'https://checkout.razorpay.com/v1/checkout.js';
      s.onload = () => resolve();
      s.onerror = () => reject(new Error('Could not load Razorpay Checkout script'));
      document.head.appendChild(s);
    });
  }

  async function startMediGuardPayment({ amount, purpose = 'teleconsultation', appointment_id = null, emergency_case_id = null, onSuccess = null }) {
    if (!amount || amount <= 0) {
      if (window.showToast) window.showToast('Invalid payment amount', 'error');
      return null;
    }

    const order = await window.api('POST', '/payments/create-order', {
      amount,
      purpose,
      appointment_id,
      emergency_case_id,
    });

    if (order.demo_mode) {
      const confirmed = window.confirm(
        `[DEMO MODE] Simulate payment of ₹${amount} for ${purpose}?\nOrder: ${order.order_id}`
      );
      if (!confirmed) return null;
      const verified = await window.api('POST', '/payments/verify', {
        order_id: order.order_id,
        payment_id: 'pay_demo_' + Date.now(),
        signature: 'demo_signature',
      });
      if (window.showToast) window.showToast('Demo payment completed!', 'success');
      if (typeof onSuccess === 'function') onSuccess(verified);
      return verified;
    }

    await _loadRazorpayScript();
    return new Promise((resolve, reject) => {
      const rzp = new window.Razorpay({
        key: order.key_id,
        amount: order.amount_paise,
        currency: order.currency,
        name: 'MediGuard AI',
        description: purpose,
        order_id: order.order_id,
        handler: async function (response) {
          try {
            const verified = await window.api('POST', '/payments/verify', {
              order_id: response.razorpay_order_id,
              payment_id: response.razorpay_payment_id,
              signature: response.razorpay_signature,
            });
            if (window.showToast) window.showToast('Payment successful!', 'success');
            if (typeof onSuccess === 'function') onSuccess(verified);
            resolve(verified);
          } catch (err) {
            if (window.showToast) window.showToast(err.message || 'Payment verification failed', 'error');
            reject(err);
          }
        },
        theme: { color: '#2563eb' },
      });
      rzp.open();
    });
  }

  async function loadMyPayments() {
    const data = await window.api('GET', '/payments/my');
    return data.payments || [];
  }

  window.startMediGuardPayment = startMediGuardPayment;
  window.loadMyPayments = loadMyPayments;
})();
