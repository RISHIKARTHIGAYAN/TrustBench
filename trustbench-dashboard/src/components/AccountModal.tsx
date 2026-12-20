import { useState } from 'react';
import { changePassword } from '../api/auth';
import { extractErrorMessage } from '../api/client';
import type { UserProfile } from '../types/auth';

interface AccountModalProps {
  user: UserProfile;
  onClose: () => void;
  onPasswordChanged: () => void;
}

export function AccountModal({ user, onClose, onPasswordChanged }: AccountModalProps) {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmNew, setConfirmNew] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    if (newPassword.length < 8) {
      setError('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirmNew) {
      setError('New passwords do not match.');
      return;
    }
    setSaving(true);
    try {
      await changePassword(currentPassword, newPassword);
      setSuccess('Password updated. Please sign in again.');
      setCurrentPassword('');
      setNewPassword('');
      setConfirmNew('');
      setTimeout(() => {
        onPasswordChanged();
      }, 1000);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(4, 7, 13, 0.75)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '20px',
        zIndex: 1000,
      }}
      role="dialog"
      aria-modal="true"
      aria-label="Account Settings"
    >
      <div className="panel" style={{ width: '100%', maxWidth: '460px', padding: '24px' }}>
        <div className="panel-header">
          <div>
            <h3 className="panel-title">Account Settings</h3>
            <p className="panel-subtitle">
              {user.full_name} ({user.email}) · {user.workspace_name}
            </p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
            Close
          </button>
        </div>

        {error && (
          <div className="state-box state-error" role="alert" style={{ marginBottom: '12px' }}>
            <div className="state-copy">
              <p>{error}</p>
            </div>
          </div>
        )}
        {success && (
          <div className="state-box" role="status" style={{ marginBottom: '12px' }}>
            <div className="state-copy">
              <p>{success}</p>
            </div>
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <label className="form-field">
            <span>Current Password</span>
            <input
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              required
            />
          </label>
          <label className="form-field">
            <span>New Password</span>
            <input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
            />
          </label>
          <label className="form-field">
            <span>Confirm New Password</span>
            <input
              type="password"
              value={confirmNew}
              onChange={(e) => setConfirmNew(e.target.value)}
              required
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? 'Updating...' : 'Change Password'}
          </button>
        </form>
      </div>
    </div>
  );
}
