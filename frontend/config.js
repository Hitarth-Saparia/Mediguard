/* config.js - Shared MediGuard Frontend Configuration & Safe HTML Helpers (Day 11) */
(function (global) {
  'use strict';

  function resolveApiOrigin() {
    if (global.MEDIGUARD_API_BASE) {
      return String(global.MEDIGUARD_API_BASE).replace(/\/$/, '');
    }
    var loc = global.location;
    if (loc && (loc.hostname === 'localhost' || loc.hostname === '127.0.0.1' || loc.protocol === 'file:')) {
      return 'http://127.0.0.1:5001';
    }
    return loc ? loc.origin : 'http://127.0.0.1:5001';
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  var origin = resolveApiOrigin();
  global.MEDIGUARD_API_ORIGIN = origin;
  if (!global.MEDIGUARD_API_BASE) {
    global.MEDIGUARD_API_BASE = origin;
  }
  global.escapeHtml = global.escapeHtml || escapeHtml;
  global.esc = global.esc || escapeHtml;
})(typeof window !== 'undefined' ? window : globalThis);
