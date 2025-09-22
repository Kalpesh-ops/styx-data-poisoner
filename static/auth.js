// Firebase Authentication Handlers - Production Version
document.addEventListener('DOMContentLoaded', function() {
    // Google Sign In Handler
    window.handleGoogleSign = async function(isRegister = false) {
        try {
            if (typeof firebase === 'undefined' || !firebase.apps.length) {
                alert('Authentication service unavailable. Please use email/password login.');
                return;
            }

            if (!window.googleProvider) {
                alert('Google sign-in not configured. Please use email/password login.');
                return;
            }
            
            const result = await firebase.auth().signInWithPopup(window.googleProvider);
            
            if (!result || !result.user) {
                throw new Error('Authentication failed');
            }
            
            const idToken = await result.user.getIdToken();
            
            const response = await fetch('/api/auth/firebase', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ 
                    idToken,
                    isRegistration: isRegister,
                    provider: 'google',
                    email: result.user.email
                })
            });

            if (!response.ok) {
                throw new Error(`Authentication failed (${response.status})`);
            }

            const data = await response.json();
            if (data.success) {
                window.location.href = '/dashboard';
            } else {
                throw new Error(data.error || 'Authentication failed');
            }
        } catch (error) {
            console.error('Google OAuth error:', error);
            let errorMessage = 'Google sign-in failed. ';
            
            if (error.code === 'auth/popup-blocked') {
                errorMessage += 'Please allow popups for this website.';
            } else if (error.code === 'auth/popup-closed-by-user') {
                errorMessage += 'Sign-in was cancelled.';
            } else {
                errorMessage += 'Please try again or use email/password login.';
            }
            
            alert(errorMessage);
        }
    };

    // Microsoft Sign In Handler
    window.handleMicrosoftSign = async function(isRegister = false) {
        alert('Microsoft sign-in coming soon. Please use Google or email/password login.');
    };

    // Firebase Auth State Observer (silent)
    if (typeof firebase !== 'undefined' && firebase.apps.length) {
        firebase.auth().onAuthStateChanged((user) => {
            // Silent monitoring - no console output
        });
    }
});