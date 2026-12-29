# Security policy

Do not open public issues containing credentials, cookies, private media URLs, signed download URLs, or personally identifying account data.

Report suspected vulnerabilities privately to the repository maintainer. Include the affected version, reproduction steps, impact, and a minimal proof of concept. Do not test against other operators' instances or download private/DRM-protected content.

Operators must keep `.env`, Instagram cookies, administrator passwords, Resend/SMTP credentials, and object-store credentials out of Git. Production startup intentionally rejects insecure authentication and CAPTCHA configuration.
