# OAuth Authentication System

A secure, production-ready authentication system supporting Google OAuth, GitHub OAuth, and Email OTP authentication for SarkarGPT.

## Features

- **Google OAuth 2.0** - Secure authentication with Google accounts
- **GitHub OAuth 2.0** - Authentication with GitHub accounts
- **Email OTP** - One-time password authentication via email
- **JWT Tokens** - Secure access and refresh token system
- **Security Best Practices** - State parameters, token expiration, rate limiting
- **Responsive UI** - Beautiful, accessible authentication interface

## Architecture

### Backend Components

1. **OAuthAuthService** (`oauth_auth.py`)
   - Token management (JWT)
   - OTP generation and verification
   - OAuth provider integration
   - User management

2. **OAuth Endpoints** (`oauth_endpoints.py`)
   - REST API endpoints
   - Provider URLs
   - Callback handling
   - Token refresh

3. **Security Features**
   - State parameter validation
   - Token expiration
   - OTP rate limiting
   - Secure password hashing

### Frontend Components

1. **OAuthLogin Component**
   - Provider selection
   - Email OTP flow
   - OAuth redirect handling
   - Token storage

## Setup Instructions

### 1. Environment Configuration

Copy the environment template:
```bash
cp .env.oauth .env
```

Fill in your OAuth credentials:

#### Google OAuth Setup
1. Go to [Google Cloud Console](https://console.cloud.google.com/apis/credentials)
2. Create new OAuth 2.0 Client ID
3. Add authorized redirect URI: `http://localhost:3001/auth/google/callback`
4. Copy Client ID and Client Secret to `.env`

#### GitHub OAuth Setup
1. Go to [GitHub Settings > Developer settings > OAuth Apps](https://github.com/settings/applications/new)
2. Create new OAuth App
3. Set Authorization callback URL: `http://localhost:3001/auth/github/callback`
4. Copy Client ID and Client Secret to `.env`

#### Email Setup (Gmail Example)
1. Enable 2-factor authentication on your Gmail account
2. Generate an App Password: [Google App Passwords](https://myaccount.google.com/apppasswords)
3. Use App Password in `SMTP_PASSWORD` field

### 2. Backend Installation

Install required packages:
```bash
pip install fastapi uvicorn httpx passlib python-jose[cryptography] python-multipart
pip install aiosmtplib email
```

### 3. Frontend Dependencies

Install required packages:
```bash
npm install framer-motion lucide-react react-toastify
```

## API Endpoints

### Authentication Providers

#### Get Provider Status
```http
GET /auth/providers/status
```

#### Google OAuth
```http
GET /auth/google/url
POST /auth/google/callback
```

#### GitHub OAuth
```http
GET /auth/github/url
POST /auth/github/callback
```

#### Email OTP
```http
POST /auth/email/request-otp
POST /auth/email/verify-otp
```

### Token Management

#### Refresh Token
```http
POST /auth/refresh
```

#### Verify Token
```http
GET /auth/verify-token
```

#### Get User Profile
```http
GET /auth/me
```

#### Logout
```http
POST /auth/logout
```

## Usage Examples

### Frontend Integration

```jsx
import OAuthLogin from './components/Auth/OAuthLogin';

function App() {
  const handleLoginSuccess = (user, tokens) => {
    // Store tokens
    localStorage.setItem('access_token', tokens.access_token);
    localStorage.setItem('refresh_token', tokens.refresh_token);
    
    // Redirect to dashboard
    window.location.href = '/dashboard';
  };

  return (
    <OAuthLogin onLoginSuccess={handleLoginSuccess} />
  );
}
```

### API Usage

#### Request OTP
```javascript
const response = await fetch('http://localhost:8001/auth/email/request-otp', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ email: 'user@example.com' })
});
```

#### Verify OTP
```javascript
const response = await fetch('http://localhost:8001/auth/email/verify-otp', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ 
    email: 'user@example.com', 
    otp: '123456',
    name: 'John Doe'
  })
});
```

#### OAuth Callback
```javascript
const response = await fetch('http://localhost:8001/auth/google/callback', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ 
    code: 'authorization_code',
    state: 'random_state_string'
  })
});
```

## Security Features

### 1. State Parameter Validation
- Generates random state for each OAuth request
- Validates state on callback to prevent CSRF attacks
- Stores state securely in sessionStorage

### 2. Token Security
- JWT tokens with expiration
- Separate access and refresh tokens
- Secure token storage recommendations

### 3. OTP Security
- 6-digit random OTP
- 10-minute expiration
- Maximum 3 attempts
- Rate limiting on requests

### 4. Email Security
- HTML email templates
- Secure SMTP configuration
- App passwords for Gmail

## Production Considerations

### 1. Environment Variables
- Use strong JWT secret key
- Configure production URLs
- Set up proper SMTP credentials

### 2. Database Integration
- Replace in-memory storage with database
- Implement proper user management
- Add session persistence

### 3. Rate Limiting
- Implement API rate limiting
- Add OTP request limits
- Monitor authentication attempts

### 4. Monitoring
- Log authentication events
- Monitor failed attempts
- Set up alerts for suspicious activity

## Troubleshooting

### Common Issues

1. **Google OAuth Redirect URI Mismatch**
   - Ensure redirect URI matches exactly in Google Console
   - Check for trailing slashes

2. **GitHub OAuth Scope Issues**
   - Verify `user:email` scope is requested
   - Check app permissions

3. **Email OTP Not Sending**
   - Verify SMTP credentials
   - Check App Password for Gmail
   - Ensure SMTP server is accessible

4. **Token Verification Failures**
   - Check JWT secret key consistency
   - Verify token expiration
   - Ensure proper token format

### Debug Mode

Enable debug logging:
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## Contributing

1. Follow security best practices
2. Add comprehensive tests
3. Update documentation
4. Use semantic versioning

## License

This authentication system is part of SarkarGPT and follows the project's license terms.

## Support

For issues and questions:
1. Check the troubleshooting section
2. Review the API documentation
3. Create an issue with detailed information

---

**Security Note**: Always keep your OAuth credentials and JWT secrets secure. Never commit them to version control.
