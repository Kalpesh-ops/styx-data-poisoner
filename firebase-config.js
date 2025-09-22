// Firebase Configuration
(function() {
    // Attempt to get config from server-injected values first
    const getConfigValue = (key) => {
        if (typeof window !== 'undefined' && window.serverConfig) {
            return window.serverConfig[key];
        }
        // Fallback to env variables in Node.js environment
        return typeof process !== 'undefined' ? process.env[key] : null;
    };

    const required = (value, name) => {
        if (!value) {
            console.error(`Missing required Firebase config value: ${name}`);
            return null;
        }
        return value;
    };

    const firebaseConfig = {
        apiKey: required(getConfigValue('FIREBASE_WEB_API_KEY'), 'FIREBASE_WEB_API_KEY'),
        authDomain: required(getConfigValue('FIREBASE_AUTH_DOMAIN'), 'FIREBASE_AUTH_DOMAIN'),
        projectId: required(getConfigValue('FIREBASE_PROJECT_ID'), 'FIREBASE_PROJECT_ID'),
        storageBucket: "styx-data-poisoner.firebasestorage.app",
        messagingSenderId: "642542392754",
        appId: "1:642542392754:web:6b523c724a2316f94f00ab"
    };

    // Initialize Firebase only if all required config is present
    const validateConfig = (config) => {
        const requiredFields = ['apiKey', 'authDomain', 'projectId'];
        const missingFields = requiredFields.filter(field => !config[field]);
        
        if (missingFields.length > 0) {
            console.error(`Firebase configuration error: Missing required fields: ${missingFields.join(', ')}`);
            return false;
        }
        return true;
    };

    // Make config available based on environment
    if (typeof module !== 'undefined' && module.exports) {
        // Node.js/CommonJS environment
        module.exports = validateConfig(firebaseConfig) ? firebaseConfig : null;
    } else if (typeof window !== 'undefined') {
        // Browser environment
        if (validateConfig(firebaseConfig)) {
            window.firebaseConfig = firebaseConfig;
            
            // Initialize Firebase
            if (typeof firebase !== 'undefined') {
                try {
                    if (!firebase.apps.length) {
                        firebase.initializeApp(firebaseConfig);
                    }
                    
                    // Initialize OAuth providers if configured
                    const auth = firebase.auth();
                    
                    // Google
                    if (getConfigValue('GOOGLE_CLIENT_ID')) {
                        auth.useDeviceLanguage();
                        const googleProvider = new firebase.auth.GoogleAuthProvider();
                        window.googleProvider = googleProvider;
                    }
                    
                    // Microsoft
                    if (getConfigValue('MICROSOFT_CLIENT_ID')) {
                        const microsoftProvider = new firebase.auth.OAuthProvider('microsoft.com');
                        window.microsoftProvider = microsoftProvider;
                    }
                    
                    // Apple
                    if (getConfigValue('APPLE_CLIENT_ID')) {
                        const appleProvider = new firebase.auth.OAuthProvider('apple.com');
                        window.appleProvider = appleProvider;
                    }
                    
                    console.log('Firebase initialized successfully');
                } catch (error) {
                    console.error('Firebase initialization error:', error);
                }
            }
        } else {
            console.error('Firebase configuration validation failed');
        }
    }
})();

/*
Setup Instructions:

1. Go to Firebase Console (https://console.firebase.google.com/)
2. Create/select project
3. Project Settings > General tab
4. "Your apps" section > Add Web App
5. Copy config values to .env file
6. Enable Authentication providers:
   - Authentication > Sign-in method
   - Enable desired providers (Google, Microsoft, Apple)
   - Add authorized domains (e.g., localhost:5000)

Required Environment Variables (.env):
FIREBASE_WEB_API_KEY=your-api-key
FIREBASE_PROJECT_ID=your-project-id
FIREBASE_AUTH_DOMAIN=your-project-id.firebaseapp.com

OAuth Provider Setup:
1. Google:
   - Google Cloud Console > Credentials
   - Create OAuth client ID
   - Add to .env:
     GOOGLE_CLIENT_ID=your-client-id
     GOOGLE_CLIENT_SECRET=your-client-secret

2. Microsoft:
   - Azure Portal > App Registrations
   - Create registration
   - Add to .env:
     MICROSOFT_CLIENT_ID=your-client-id
     MICROSOFT_CLIENT_SECRET=your-client-secret

3. Apple:
   - Apple Developer Console
   - Sign In with Apple setup
   - Add to .env:
     APPLE_CLIENT_ID=your-client-id
     APPLE_CLIENT_SECRET=your-client-secret
*/
