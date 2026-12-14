const express = require('express');
const app = express();
// session secret is read from the environment, never hard-coded
app.set('secret', process.env.SESSION_SECRET);
const port = process.env.PORT || 4000;
mongoose.connect(process.env['MONGODB_URI']);
app.listen(port);
