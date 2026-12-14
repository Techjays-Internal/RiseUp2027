From: HotelPay Platform <platform@hotelpay.example>
Subject: The /api/collect endpoint retires on 30 April 2027

Hello partner,

On 30 April 2027 we will switch off POST https://pay.hotelpay.example/api/collect.
Please move to POST https://pay.hotelpay.example/api/v2/collect before that date.

The request body is unchanged (amount in paise, booking reference), but v2 also requires an
`Idempotency-Key` header on every request. Requests without it will be rejected.

Only HotelPay integrations are affected. Other payment providers are not part of this change.

Regards,
HotelPay Platform Team
