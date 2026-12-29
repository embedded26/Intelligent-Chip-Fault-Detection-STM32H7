# Security

Please report a problem privately through GitHub's "Report a vulnerability" (Security Advisories)
feature, with the file, the steps and the effect. Do not open a public issue for it.

The library has no network interface. It checks all sizes and accepts any tensor content. It cannot
check that a pointer really leads to a buffer of the stated size. That is up to the caller.
