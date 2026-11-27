/**
 * SpendWise - Amazon Cognito Authentication Helper
 */

const AUTH_STORAGE_KEY = 'spendwise-auth';
let pendingConfirmEmail = '';

function getCognitoConfig() {
    const cfg = window.APP_CONFIG || {};
    return {
        region: cfg.COGNITO_REGION || 'ap-south-1',
        clientId: cfg.COGNITO_CLIENT_ID || ''
    };
}

async function cognitoCall(action, payload) {
    const { region } = getCognitoConfig();
    const res = await fetch(`https://cognito-idp.${region}.amazonaws.com/`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-amz-json-1.1',
            'X-Amz-Target': `AWSCognitoIdentityProviderService.${action}`
        },
        body: JSON.stringify(payload)
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
        const err = new Error(data.message || data.Message || 'Authentication failed.');
        err.code = (data.__type || '').split('#').pop();
        throw err;
    }
    return data;
}

function getSession() {
    try {
        return JSON.parse(localStorage.getItem(AUTH_STORAGE_KEY) || 'null');
    } catch {
        return null;
    }
}

function saveSession(email, authResult) {
    const prev = getSession() || {};
    const session = {
        email: email || prev.email || '',
        idToken: authResult.IdToken,
        accessToken: authResult.AccessToken || prev.accessToken || '',
        refreshToken: authResult.RefreshToken || prev.refreshToken || '',
        expiresAt: Date.now() + (authResult.ExpiresIn || 3600) * 1000
    };
    localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(session));
    return session;
}

function clearSession() {
    localStorage.removeItem(AUTH_STORAGE_KEY);
}

function isAuthenticated() {
    const session = getSession();
    return Boolean(session && session.idToken);
}

async function getValidIdToken() {
    const session = getSession();
    if (!session || !session.idToken) return null;

    // Refresh automatically if within 60 seconds of expiry
    if (Date.now() < (session.expiresAt || 0) - 60000) {
        return session.idToken;
    }

    if (!session.refreshToken) {
        clearSession();
        return null;
    }

    try {
        const { clientId } = getCognitoConfig();
        const data = await cognitoCall('InitiateAuth', {
            AuthFlow: 'REFRESH_TOKEN_AUTH',
            ClientId: clientId,
            AuthParameters: { REFRESH_TOKEN: session.refreshToken }
        });
        if (data.AuthenticationResult && data.AuthenticationResult.IdToken) {
            saveSession(session.email, data.AuthenticationResult);
            return data.AuthenticationResult.IdToken;
        }
    } catch {
        clearSession();
    }
    return null;
}

async function authFetch(url, options = {}) {
    const token = await getValidIdToken();
    if (!token) {
        handleLogout('Please sign in to continue.');
        throw new Error('Not authenticated');
    }

    const headers = new Headers(options.headers || {});
    headers.set('Authorization', `Bearer ${token}`);

    const res = await fetch(url, { ...options, headers });
    if (res.status === 401) {
        handleLogout('Session expired. Please sign in again.');
    }
    return res;
}

function setAuthError(msg) {
    const box = document.getElementById('authErrorBox');
    if (!box) return;
    if (msg) {
        box.textContent = msg;
        box.classList.remove('hidden');
    } else {
        box.textContent = '';
        box.classList.add('hidden');
    }
}

function switchAuthMode(mode) {
    setAuthError('');
    const tabs = document.getElementById('authTabs');
    const tabLogin = document.getElementById('tabLogin');
    const tabSignup = document.getElementById('tabSignup');
    const loginForm = document.getElementById('loginForm');
    const signupForm = document.getElementById('signupForm');
    const confirmForm = document.getElementById('confirmForm');
    const subtitle = document.getElementById('authSubtitle');

    loginForm.classList.add('hidden');
    signupForm.classList.add('hidden');
    confirmForm.classList.add('hidden');
    tabs.classList.remove('hidden');

    if (mode === 'login') {
        tabLogin.classList.add('active');
        tabSignup.classList.remove('active');
        loginForm.classList.remove('hidden');
        subtitle.textContent = 'Sign in to manage your personal expenses';
    } else if (mode === 'signup') {
        tabSignup.classList.add('active');
        tabLogin.classList.remove('active');
        signupForm.classList.remove('hidden');
        subtitle.textContent = 'Create a free SpendWise account';
    } else if (mode === 'confirm') {
        tabs.classList.add('hidden');
        confirmForm.classList.remove('hidden');
        subtitle.textContent = `Enter the verification code sent to ${pendingConfirmEmail}`;
    }
}

function showAuthenticatedUI(email) {
    document.getElementById('authSection').classList.add('hidden');
    document.getElementById('dashboardMain').classList.remove('hidden');
    document.getElementById('userMenu').classList.remove('hidden');
    document.getElementById('exportCsvBtn').classList.remove('hidden');
    document.getElementById('openAddModalBtn').classList.remove('hidden');
    document.getElementById('userEmailPill').textContent = email || '';
    refreshIcons();
}

function showUnauthenticatedUI() {
    document.getElementById('authSection').classList.remove('hidden');
    document.getElementById('dashboardMain').classList.add('hidden');
    document.getElementById('userMenu').classList.add('hidden');
    document.getElementById('exportCsvBtn').classList.add('hidden');
    document.getElementById('openAddModalBtn').classList.add('hidden');
    document.getElementById('userEmailPill').textContent = '';
    switchAuthMode('login');
    refreshIcons();
}

async function handleLogout(noticeMessage) {
    const session = getSession();
    if (session && session.accessToken) {
        cognitoCall('GlobalSignOut', { AccessToken: session.accessToken }).catch(() => {});
    }
    clearSession();

    // Clear dashboard state from previous user
    if (typeof state !== 'undefined') {
        state.expenses = [];
        state.stats = null;
        if (state.charts.category) {
            state.charts.category.destroy();
            state.charts.category = null;
        }
        if (state.charts.monthly) {
            state.charts.monthly.destroy();
            state.charts.monthly = null;
        }
    }
    const tbody = document.getElementById('expensesTableBody');
    if (tbody) tbody.innerHTML = '';

    showUnauthenticatedUI();
    if (noticeMessage && typeof showToast === 'function') {
        showToast('Signed Out', noticeMessage, 'info');
    }
}

function setupAuthListeners() {
    document.getElementById('tabLogin').addEventListener('click', () => switchAuthMode('login'));
    document.getElementById('tabSignup').addEventListener('click', () => switchAuthMode('signup'));
    document.getElementById('logoutBtn').addEventListener('click', () => handleLogout('You have been signed out.'));

    document.getElementById('loginForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        setAuthError('');
        const email = document.getElementById('loginEmail').value.trim().toLowerCase();
        const password = document.getElementById('loginPassword').value;
        const btn = document.getElementById('loginSubmitBtn');
        if (!email || !password) {
            setAuthError('Please enter your email and password.');
            return;
        }
        btn.disabled = true;
        try {
            const { clientId } = getCognitoConfig();
            const data = await cognitoCall('InitiateAuth', {
                AuthFlow: 'USER_PASSWORD_AUTH',
                ClientId: clientId,
                AuthParameters: { USERNAME: email, PASSWORD: password }
            });
            saveSession(email, data.AuthenticationResult);
            e.target.reset();
            showAuthenticatedUI(email);
            await loadDashboardData();
        } catch (err) {
            if (err.code === 'UserNotConfirmedException') {
                pendingConfirmEmail = email;
                const { clientId } = getCognitoConfig();
                cognitoCall('ResendConfirmationCode', { ClientId: clientId, Username: email }).catch(() => {});
                switchAuthMode('confirm');
                setAuthError('Account not verified yet. Enter the code sent to your email.');
            } else {
                setAuthError(err.message);
            }
        } finally {
            btn.disabled = false;
        }
    });

    document.getElementById('signupForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        setAuthError('');
        const email = document.getElementById('signupEmail').value.trim().toLowerCase();
        const password = document.getElementById('signupPassword').value;
        const btn = document.getElementById('signupSubmitBtn');
        if (!email || !password) {
            setAuthError('Please enter an email and password.');
            return;
        }
        btn.disabled = true;
        try {
            const { clientId } = getCognitoConfig();
            const data = await cognitoCall('SignUp', {
                ClientId: clientId,
                Username: email,
                Password: password,
                UserAttributes: [{ Name: 'email', Value: email }]
            });
            pendingConfirmEmail = email;
            e.target.reset();
            if (data.UserConfirmed) {
                switchAuthMode('login');
                document.getElementById('loginEmail').value = email;
                showToast('Account Created', 'You can now sign in.', 'success');
            } else {
                switchAuthMode('confirm');
                showToast('Verify Email', 'Check your inbox for the 6-digit code.', 'info');
            }
        } catch (err) {
            setAuthError(err.message);
        } finally {
            btn.disabled = false;
        }
    });

    document.getElementById('confirmForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        setAuthError('');
        const code = document.getElementById('confirmCode').value.trim();
        const btn = document.getElementById('confirmSubmitBtn');
        if (!code || !pendingConfirmEmail) {
            setAuthError('Please enter the verification code.');
            return;
        }
        btn.disabled = true;
        try {
            const { clientId } = getCognitoConfig();
            await cognitoCall('ConfirmSignUp', {
                ClientId: clientId,
                Username: pendingConfirmEmail,
                ConfirmationCode: code
            });
            e.target.reset();
            switchAuthMode('login');
            document.getElementById('loginEmail').value = pendingConfirmEmail;
            showToast('Email Verified', 'Your account is ready — please sign in.', 'success');
        } catch (err) {
            setAuthError(err.message);
        } finally {
            btn.disabled = false;
        }
    });

    document.getElementById('resendCodeBtn').addEventListener('click', async () => {
        if (!pendingConfirmEmail) return;
        setAuthError('');
        try {
            const { clientId } = getCognitoConfig();
            await cognitoCall('ResendConfirmationCode', {
                ClientId: clientId,
                Username: pendingConfirmEmail
            });
            showToast('Code Resent', `Sent a new code to ${pendingConfirmEmail}.`, 'info');
        } catch (err) {
            setAuthError(err.message);
        }
    });
}

async function initAuth() {
    setupAuthListeners();
    const token = await getValidIdToken();
    if (token) {
        const session = getSession();
        showAuthenticatedUI(session ? session.email : '');
        await loadDashboardData();
    } else {
        showUnauthenticatedUI();
    }
}
