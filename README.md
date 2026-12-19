<p align="center">
  <img src="docs/banner.svg" alt="ClassicCinema: book movie tickets in Riyadh" width="100%">
</p>

<p align="center">
  <img alt="Django 5.2" src="https://img.shields.io/badge/Django-5.2-0C4B33?logo=django&logoColor=white">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white">
  <img alt="Three.js" src="https://img.shields.io/badge/Three.js-3D%20hall-000000?logo=threedotjs&logoColor=white">
  <img alt="Moyasar" src="https://img.shields.io/badge/Payments-Moyasar-1D4ED8">
  <img alt="OpenAI" src="https://img.shields.io/badge/AI-OpenAI-412991?logo=openai&logoColor=white">
  <img alt="148 tests" src="https://img.shields.io/badge/tests-148%20passing-2ea44f">
  <img alt="Arabic and English" src="https://img.shields.io/badge/language-العربية%20%7C%20English-c0392b">
</p>

<p align="center">
  <a href="#-see-it-in-action">Demo</a> ·
  <a href="#-screenshots">Screenshots</a> ·
  <a href="#-uml-diagrams">UML</a> ·
  <a href="#-wireframes">Wireframes</a> ·
  <a href="#-the-team">Team</a> ·
  <a href="#features">Features</a> ·
  <a href="#setup-fresh-copy">Setup</a> ·
  <a href="#user-stories">User stories</a>
</p>

# Classic Cinema

**ClassicCinema** is a movie theater booking site for Riyadh, built with Django. Pick a movie and a showtime, sit in any seat
in a 3D copy of the hall before you book, add popcorn and drinks (the best deal is applied by itself), pay online with **Moyasar** (mada, Visa, Mastercard,
Apple Pay, STC Pay), and get one QR-code ticket per seat on the site **and by email (Gmail)**. The team runs the cinema from a sales dashboard,
manages movies, actors and the snacks menu, moderates reviews, and gives each employee exactly the permissions they need.

- **Team:** Fares (team leader) · Wesam · Sami. Who built what is in [The team](#-the-team).
- **User stories:** [User stories](#user-stories) (in this file)
- **UML:** [class diagrams and sequence diagrams](#-uml-diagrams) (shown below, click an image to open it full size)
- **Wireframes:** [every page](#-wireframes) (shown below)
- **Built with:** Django 5.2 · Bootstrap 5 (utilities) + Bootstrap Icons · Three.js · Moyasar · Gmail SMTP · django-storages (Cloudflare R2) / Cloudinary

## 🎬 See it in action

<p align="center">
  <img src="docs/demo.gif" alt="Home page, all movies, a movie page, choosing seats, the 3D view from the seat and the e-ticket" width="88%">
</p>
<p align="center"><sub>Home page → All movies → a movie → choose your seats → sit in your seat in 3D → the e-ticket with one QR per seat</sub></p>

## 📸 Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/home.jpg" alt="Home page"><br><b>Home</b>: the big screen shows this week's movies and showtimes</td>
    <td width="50%"><img src="docs/screenshots/home-arabic.jpg" alt="Home page in Arabic"><br><b>Arabic (default)</b>: the whole site turns right-to-left</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/all-movies.jpg" alt="All movies"><br><b>All movies</b>: search, categories, age ratings, sorting and pages</td>
    <td><img src="docs/screenshots/movie-page.jpg" alt="Movie page"><br><b>Movie page</b>: scores, gallery, cast and reviews</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/showtimes.jpg" alt="Showtimes"><br><b>Step 1</b>: pick a day, a cinema and a time</td>
    <td><img src="docs/screenshots/seats.jpg" alt="Seat map"><br><b>Step 2</b>: the seat map with live prices</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/hall-3d.jpg" alt="3D view from the seat"><br><b>3D hall</b>: sit in your seat and play the trailer on the screen</td>
    <td><img src="docs/screenshots/snacks-menu.jpg" alt="Snacks menu"><br><b>Snacks & deals</b>: the best deal is applied by itself</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/e-ticket.jpg" alt="E-ticket"><br><b>E-ticket</b>: paid with Moyasar, one QR code per seat</td>
    <td><img src="docs/screenshots/my-bookings.jpg" alt="My bookings"><br><b>My bookings</b>: upcoming and past bookings, cancel, find a booking</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/dashboard.jpg" alt="Sales dashboard"><br><b>Dashboard</b>: real sales, tickets, snacks and the AI sales report</td>
    <td><img src="docs/screenshots/ticket-scanner.jpg" alt="Ticket checker"><br><b>Hall entrance</b>: scan a QR with the phone camera or type the code</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/movie-page-light.jpg" alt="Light mode"><br><b>Light mode</b>: remembered between pages</td>
    <td><img src="docs/screenshots/actors.jpg" alt="Actors"><br><b>Actors</b>: every actor with their movies</td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/mobile-home.jpg" alt="Home page on a phone" width="250">
  &nbsp;&nbsp;
  <img src="docs/screenshots/mobile-seats.jpg" alt="Seat map on a phone" width="250">
  <br><sub>On a phone</sub>
</p>

## 📐 UML diagrams

Click any diagram to open it full size.

<p align="center">
  <a href="docs/diagrams/uml-0-overview.png"><img src="docs/diagrams/uml-0-overview.png" alt="UML overview" width="90%"></a>
  <br><b>Overview</b>: every model of the 6 apps and how they are linked
</p>

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/diagrams/uml-1-accounts-movies.png"><img src="docs/diagrams/uml-1-accounts-movies.png" alt="Accounts & movies"></a><br><b>Accounts & movies</b>: User, Profile, Bookmark, Movie, MovieImage, Review, Actor</td>
    <td width="50%" valign="top"><a href="docs/diagrams/uml-2-booking-payments.png"><img src="docs/diagrams/uml-2-booking-payments.png" alt="Bookings & payments"></a><br><b>Bookings & payments</b>: Cinema, Hall, Showtime, Booking, BookingSeat, BookingItem, Ticket, Payment</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/diagrams/uml-3-menu-system.png"><img src="docs/diagrams/uml-3-menu-system.png" alt="Menu & system"></a><br><b>Menu, deals & system records</b>: MenuItem, Offer, BookingItem, WebhookEvent</td>
    <td width="50%" valign="top">
      <a href="docs/diagrams/payment-sequence.png"><img src="docs/diagrams/payment-sequence.png" alt="Payment sequence"></a><br>
      <b>Paying (sequence)</b>: browser → our server → Moyasar, and why the server checks every payment
      <br><br>
      <a href="docs/diagrams/scanner-sequence.png"><img src="docs/diagrams/scanner-sequence.png" alt="Scanner sequence"></a><br>
      <b>Ticket scanner (sequence)</b>: the phone camera reads the signed QR and the server admits the ticket once
    </td>
  </tr>
</table>

## 🧩 Wireframes

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/wireframes/wireframes-1-browse.png"><img src="docs/wireframes/wireframes-1-browse.png" alt="Browse"></a><br><b>Browse (desktop)</b>: home, all movies, movie details, step 1 showtime</td>
    <td width="50%" valign="top"><a href="docs/wireframes/wireframes-2-booking.png"><img src="docs/wireframes/wireframes-2-booking.png" alt="Booking & paying"></a><br><b>Booking & paying (desktop)</b>: seats and 3D, snacks, your details, payment with Moyasar</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/wireframes/wireframes-3-after-payment.png"><img src="docs/wireframes/wireframes-3-after-payment.png" alt="After the payment"></a><br><b>After the payment</b>: e-ticket, confirmation email, My bookings, log in / sign up</td>
    <td width="50%" valign="top"><a href="docs/wireframes/wireframes-4-staff.png"><img src="docs/wireframes/wireframes-4-staff.png" alt="Staff"></a><br><b>Staff pages</b>: dashboard and permissions</td>
  </tr>
</table>

<p align="center">
  <a href="docs/wireframes/wireframes-5-phone.png"><img src="docs/wireframes/wireframes-5-phone.png" alt="Phone wireframes" width="80%"></a>
  <br><b>Phone layout</b>: seats, payment, e-ticket and the ticket scanner
</p>

## 👥 The team

<p align="center">
  <img src="docs/team.svg" alt="Fares, Wesam and Sami" width="100%">
</p>

| | Member | Role | What they built |
|---|---|---|---|
| 🎬 | **Fares** | Team leader, owns the repository, reviews and merges the pull requests | Project setup, movie and actor management, light/dark mode, booking steps 1-2 and the 3D hall, emails, dashboard, roles, AI movie picks and sales report, trailers on R2 |
| 🍿 | **Wesam** | Works on a fork, opens pull requests | Actors and movies models, seed data, accounts, favorites, reviews, snacks step, booking details and My bookings, Arabic and translations, error pages, showtime scheduling, tests |
| 🎟️ | **Sami** | Works on a fork, opens pull requests | Movie and actor pages, food menu, home page, Moyasar payments, tickets with QR and the scanner, Cloudinary and R2 storage, AI review summaries, tests, docs, pip freeze |

We built the project in **45 commits over 5 days** (15 each): Fares commits to the repository, Wesam and Sami work on their forks and send pull requests that Fares reviews and merges.

## The problem

Booking a cinema seat usually means guessing: you choose "F7" from a grid and only find out at the show that it is
too close, too far or behind a pillar, and the ticket is lost somewhere in a screenshot. ClassicCinema lets you **see your
exact view before you pay**, keeps every ticket on your account and in your email, and gives the cinema team live
numbers instead of spreadsheets.

## Features

- **Accounts:** sign up, log in, log out (Django authentication), profile with photo (OneToOne `Profile`), edit profile.
- **Movies & actors:** search, filter by many categories and age ratings at once, sort (top rated, most reviewed...),
  6 a page; details with gallery, cast, average and highest score; reviews (one per user, editable).
- **Favorites** (ManyToMany) and **Watch later** bookmarks (ForeignKeys).
- **Booking in 6 steps** with a **3D hall** (Three.js), snacks menu with sizes and automatic deals, **Moyasar payment**,
  e-ticket with **one QR code per seat**. Seats are held while the customer pays, and a seat can never be sold twice
  (`UniqueConstraint` + `transaction.atomic()` + `select_for_update()`).
- **Payments verified by the server**: a booking is confirmed only after the server fetched the payment from Moyasar's API
  (status, amount, currency), from the callback, the webhook or `reconcile_payments`. Duplicate payments and late
  payments for resold seats are refunded automatically (see [Payments with Moyasar](#payments-with-moyasar)).
- **Confirmation email through Gmail SMTP** (sent by the server after the payment is verified): *Booking Confirmed*, the poster,
  cinema and branch, date, time, auditorium, seats, total paid, the booking reference, PAID, and a QR code for each ticket.
  If the email fails the booking stays confirmed, and it can be sent again (see [Confirmation email](#confirmation-email-gmail)).
- **Images and videos on the cloud:** every upload (posters, galleries, actors, the menu, profile photos, trailers)
  goes to Cloudflare R2 automatically with **django-storages**, or to Cloudinary (`MEDIA_STORAGE` in `.env`).
  The sample images are not in Git: `seed_media.json` lists them (see [the cloud](#images-and-videos-on-the-cloud-django-storages--cloudflare-r2)).
- **Check tickets** at the hall entrance (staff): scan the QR, see if it is genuine and valid, admit it once.
- **Admin dashboard** (the home page of staff with `bookings.view_booking`): total revenue, ticket and snack money,
  deal discounts, a sales chart by show day, every movie's tickets sold and earnings, the three experiences with the most
  booked one marked, cinemas, the latest bookings, and live payments, refunds, check-ins and emails. It counts the real
  online bookings only.
- **Permissions page** `accounts/team/` (superusers only): every account with search and filters; make a customer
  an employee in one click; tick groups and single permissions (view / add / change / delete / check for every part of
  the site). Nobody can change their own access, and the "Users & groups" permissions are never given from the site
  (whoever can change users could make himself a superuser).
- **Roles:** Editors (view / add / change / delete movies and actors only), Moderators (delete reviews, no editing),
  Ticket checkers (the scanner), superusers (everything). Buttons follow `perms`,
  views check `login_required`, `permission_required`, `user.has_perm()` and ownership (another customer's ticket answers 403).
- **AI (OpenAI)**, called only from the server (`main/ai.py`) with the key in `.env` (`OPENAI_API_KEY`); it answers in
  the visitor's language:
  - **What viewers say:** a 2-sentence summary of a movie's reviews in English and Arabic, written again when a review
    is posted, edited or deleted, and saved on the movie (opening the page never calls the AI).
    `python manage.py ai_summaries` writes them all.
  - **What to watch tonight?** `tonight/` (logged in): the visitor writes their mood and gets up to 3 movies showing
    this week, each with a reason and a Book button. The AI may only pick from the movies we send it.
  - **AI sales report** on the dashboard: the numbers in plain words (a POST button, so only a click spends money).
  - Without a key, or if OpenAI doesn't answer, the site works the same without these parts. The tests never call
    OpenAI: they replace `ask_ai()` with a fake answer (`unittest.mock`).
- **Arabic and English**: the site opens in Arabic (right to left, the Thmanyah Sans font); the **EN / ع** button in
  the navigation bar switches the language and keeps it (cookie). Every page, message, form, JavaScript text and email
  is translated, and each booking's emails come in the language it was booked in.
- **Light and dark mode** on every page, kept between pages and visits (cookie + localStorage).
- Confirmation pages before every delete or cancel, messages after every change, custom 403 / 404 / 500 pages,
  responsive layout for phone, tablet and desktop.
- Django Admin with custom columns, search, filters and inlines.
- 130 unit tests (payments, holds, refunds, QR tickets, check-in and emails with a fake Moyasar API).

## User stories

### Visitor (not logged in)
- As a visitor, I want to see the movies showing this week so that I can decide what to watch.
- As a visitor, I want to search movies and tick several categories and age ratings at once so that I find a movie for my whole family.
- As a visitor, I want to see a movie's average and highest score, reviews, cast and gallery so that I know if it is good.
- As a visitor, I want to choose a day, cinema, experience and time so that the showing fits my plans.
- As a visitor, I want to sit in a seat in a 3D copy of the hall before I book so that I know my view of the screen.
- As a visitor, I want to create an account with my name, email and password so that my tickets are kept for me.

### Customer (logged in)
- As a customer, I want to log in and log out so that only I can see my bookings.
- As a customer, I want to describe my mood and get up to three movies showing this week (AI) so that I choose faster.
- As a customer, I want a short summary of what viewers say about a movie (AI) so that I don't read every review.
- As a customer, I want my seats to be kept while I log in so that I don't have to choose them again.
- As a customer, I want to add popcorn, drinks and snacks, and get the best deal by itself, so that I pay less.
- As a customer, I want my details to be filled from my account so that booking is faster.
- As a customer, I want to receive my e-ticket in my Gmail inbox, with the same design and QR code as on the site, so that I can show it at the entrance.
- As a customer, I want to send the e-ticket to my email again so that I can find it if I lose it.
- As a customer, I want to see my upcoming and past bookings on any device and cancel an upcoming one (after a confirmation) so that my plans can change.
- As a customer, I want to write one review per movie and edit or delete it so that my opinion stays up to date.
- As a customer, I want to add movies to my favorites and to "Watch later" so that I can find them again.
- As a customer, I want a profile with a photo, bio, mobile number and favorite category so that the site feels mine and suggests movies.
- As a customer, I want to switch between light and dark mode and keep my choice on every page.
- As a customer, I must not be able to open another customer's ticket by its link.
- As a customer, I want my seats held while I pay so that nobody takes them during checkout.
- As a customer, I want to pay online with mada, Visa or Mastercard (Moyasar) and see clearly if my card was declined or the payment was cancelled, so that I can try again.
- As a customer, I want a confirmation email with one QR code per seat so that each person in my group can get in.
- As a customer, I want my money back automatically if I cancel or if I was charged twice.

### Editor (employee)
- As an editor, I want to add, edit and delete movies (with gallery and trailer), actors, menu items and deals so that the site is up to date.
- As an editor, I want to be asked before deleting so that I don't remove something by mistake.
- As an editor, I want to see the sales dashboard so that I know which movies sell.

### Moderator (employee)
- As a moderator, I want a page with all reviews, filtered by movie and score, so that I can remove bad reviews quickly.

### Ticket checker (employee at the hall entrance)
- As a ticket checker, I want to scan a ticket's QR code with my phone and have valid tickets admitted automatically so that the queue moves fast.
- As a ticket checker, I want used, forged, cancelled, too early and too late tickets refused with the reason so that nobody gets in twice or at the wrong show.

### Admin (superuser)
- As the admin, I want my home page to be a dashboard with total revenue, ticket and snack money, a sales chart, each movie's tickets and earnings, and the most booked experience, so that I see the business at a glance.
- As the admin, I want the dashboard numbers explained in a few sentences (AI) so that I see what to do next week.
- As the admin, I want a Permissions page with every account so that I can make a customer an employee and give them groups and single permissions.
- As the admin, I want the Django Admin panel with search and filters so that I can fix any record.
- As the admin, I want to see every payment, refund, ticket check-in and email attempt so that I can answer a customer's question about their booking.

## Setup (fresh copy)

```
python -m venv venv
venv\Scripts\activate                # Windows   (Mac/Linux: source venv/bin/activate)
python -m pip install -r requirements.txt
copy .env.example .env               # Mac/Linux: cp .env.example .env   then put your values in .env
python manage.py migrate             # also makes the Editors, Moderators and Ticket checkers groups
python manage.py seed_movies         # movies, actors, reviews, cinemas, 7 days of showtimes, snacks and deals
                                     # (empty halls; add --sample-sales to seed_cinemas for fake box office sales)
python manage.py ai_summaries        # optional: the AI summaries of the reviews (needs OPENAI_API_KEY in .env)
python manage.py create_demo_users   # admin, editor, moderator, door, customer (passwords from .env)
python manage.py test
python manage.py runserver
```

The dashboard shows the **real online bookings** (paid through Moyasar). Older databases had fake box office sales:
remove them with `python manage.py remove_sample_sales` (their seats become free).

Open http://127.0.0.1:8000/ . Log in as **admin** to see the dashboard and the Permissions page, as **customer** to book.

### The .env file (never commit it)

| Key | What |
|---|---|
| `DJANGO_SECRET_KEY` | a long random text |
| `DJANGO_DEBUG` | `True` while developing, `False` when published |
| `DJANGO_ALLOWED_HOSTS` | e.g. `127.0.0.1,localhost` |
| `DEMO_USERS_PASSWORD` / `DEMO_ADMIN_PASSWORD` | the passwords of the demo accounts (admin can have its own) |
| `MEDIA_STORAGE` | `s3` (R2 with django-storages), `cloudinary` or `local`; empty = automatic |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | the R2 API token (secret) |
| `AWS_STORAGE_BUCKET_NAME` / `AWS_S3_ENDPOINT_URL` | the bucket and `https://<account id>.r2.cloudflarestorage.com` |
| `AWS_S3_CUSTOM_DOMAIN` | the bucket's public address (`pub-....r2.dev`); empty = signed links |
| `CLOUDINARY_URL` | `cloudinary://<api key>:<api secret>@<cloud name>`: images and videos on Cloudinary's CDN |
| `MOYASAR_PUBLISHABLE_KEY` / `MOYASAR_SECRET_KEY` | Moyasar API keys: `pk_test_`/`sk_test_` while developing, `pk_live_`/`sk_live_` in production |
| `MOYASAR_WEBHOOK_SECRET` | the secret token of the Moyasar webhook (`SITE_URL/booking/payments/webhook/`) |
| `MOYASAR_METHODS` | `creditcard` (add `applepay`, `stcpay` when enabled on your Moyasar account) |
| `BOOKING_HOLD_MINUTES` | how long the seats are held while paying (15) |
| `SMTP_USER` | the Gmail address that sends the e-tickets and the password codes |
| `SMTP_PASSWORD` | a Google **App Password** (Google Account > Security > 2-Step Verification > App passwords), not the normal password |
| `OTP_LOG_TO_CONSOLE` | `True` prints the emails in the terminal instead of sending them |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | optional: the AI parts (review summaries, What to watch tonight?, sales report); `gpt-5-mini` by default |
| `SITE_URL` | the site's address for the links inside the emails (Moyasar sends the customer back to the address they paid from) |

Without the Moyasar keys the payment step says online payment is not set up. Without `SMTP_USER` and `SMTP_PASSWORD` the emails are
printed in the terminal. `python manage.py check` warns about unsafe payment settings (for example live keys with DEBUG on).

### Demo accounts and permissions

Put the passwords in `.env` first: `DEMO_USERS_PASSWORD` (every demo account) and, optionally, `DEMO_ADMIN_PASSWORD`
(admin only). They are never written in the code or printed. Then `python manage.py create_demo_users` makes `admin`
(superuser), `editor` (Editors), `moderator` (Moderators), `door` (Ticket checkers) and `customer`. To change what someone can do, log in as admin and open **Permissions** (account menu > Staff), or use
**Admin > Users**. Showtimes are made for 7 days: run `python manage.py seed_cinemas` again on another day to add the missing days.

## Languages (Arabic / English)

- Django's translation system: `{% translate %}` / `{% blocktranslate %}` in the templates, `gettext` in the Python
  code, `gettext()` in JavaScript (Django's JavaScript catalog at `/jsi18n/`). The Arabic texts are in
  `locale/ar/LC_MESSAGES/django.po` (pages) and `djangojs.po` (JavaScript); the compiled `.mo` files are in Git, so
  nothing has to be installed to run the site.
- The language is chosen by `main/middleware.py` (cookie `language`, Arabic by default) and changed by Django's
  `set_language` view. `<html lang dir>` follows it; `main/static/main/css/rtl.css` holds the Thmanyah Sans font and the
  right-to-left fixes. The seat map keeps the real layout of the hall in both languages.
- The sample menu, deals, cinemas and halls are translated too (`main/content_i18n.py`, the `|tr` filter).
  Movie titles, descriptions and reviews are shown as they were written.
- After changing a text: `python manage.py makemessages -l ar` and `python manage.py makemessages -d djangojs -l ar`,
  translate the new lines in the `.po` files, then `python manage.py compilemessages` (needs GNU gettext:
  `apt install gettext`, or on Windows the gettext tools from https://mlocati.github.io/articles/gettext-iconv-windows.html).

## Payments with Moyasar

- The card form is Moyasar's (Moyasar.js): the card goes straight to Moyasar, never to this site. The secret key is
  only used by the server.
- *Continue to payment* holds the seats for `BOOKING_HOLD_MINUTES`. A booking becomes **confirmed** only when the server
  has fetched the payment from Moyasar's API and checked its status, amount and currency: from the return page, the
  webhook (`/booking/payments/webhook/`, checked with `MOYASAR_WEBHOOK_SECRET`) or `python manage.py reconcile_payments`.
  The address the customer comes back to is never trusted on its own.
- A second payment for the same booking, or a payment that arrives after the seats were sold to someone else, is
  refunded automatically. Cancelling a paid booking before the show refunds it.
- Test cards (test mode): `4111 1111 1111 1111` succeeds, `4123 1200 0109 0109` is declined; any future date, CVC `123`.
- Going live: change the keys in `.env` to `pk_live_` / `sk_live_`, `DJANGO_DEBUG=False`, an `https://` `SITE_URL`.
  No code changes.

## Confirmation email (Gmail)

After the payment is verified, the **server** sends the email through Gmail's SMTP server (`bookings/emails.py`) with the
account in `.env`. The design is in `bookings/templates/bookings/email/ticket.html`.

1. Google Account > **Security** > turn on **2-Step Verification**.
2. **2-Step Verification > App passwords**: make one (16 letters).
3. In `.env`: `SMTP_USER=` the Gmail address, `SMTP_PASSWORD=` the 16 letters without spaces, `OTP_LOG_TO_CONSOLE=False`.

Every picture (logo, *Booking Confirmed* header, the movie poster and one QR per ticket) is **inside** the email, so it
shows everywhere without an image host. The QR codes hold only a signed ticket code, nothing private.
If an email fails the booking stays confirmed: **Email again** on the e-ticket page, or `python manage.py send_pending_tickets`.
Gmail may put the very first email to a new address in Spam: mark it *Not spam* once.

## Images and videos on the cloud (django-storages + Cloudflare R2)

Every file a user uploads (posters, galleries, actors, the menu, profile photos, trailers) is sent to a cloud provider
automatically by [django-storages](https://django-storages.readthedocs.io/) (`storages.backends.s3.S3Storage`,
set in `STORAGES` in `classiccinema/settings.py`). The code only uses Django's storage API (`field.save`, `.url`,
`.open`, `.delete`), so nothing else changes. `MEDIA_STORAGE` in `.env` chooses where the files go:

| `MEDIA_STORAGE` | Where |
|---|---|
| `s3` | Cloudflare R2 (or Amazon S3 / Backblaze B2 / any S3 provider) with django-storages |
| `cloudinary` | Cloudinary's CDN (`main/storage.py`), still supported |
| `local` | the `media/` folder (the tests always use it) |
| empty | automatic: `s3` when the `AWS_` keys are set, else `cloudinary` when `CLOUDINARY_URL` is set, else `local` |

**Set up Cloudflare R2 (free: 10 GB, no bandwidth fees):**
1. Cloudflare dashboard > **R2** > **Create bucket** (for example `classiccinema`).
2. Bucket > **Settings** > **Public access** > allow the **R2.dev subdomain**, and copy it (`pub-....r2.dev`).
3. Bucket > **Settings** > **CORS policy** (the 3D hall draws an uploaded trailer as a WebGL texture):
   ```json
   [{"AllowedOrigins": ["*"], "AllowedMethods": ["GET", "HEAD"], "AllowedHeaders": ["*"], "MaxAgeSeconds": 86400}]
   ```
4. R2 > **Manage API tokens** > **Create API token** > *Object Read & Write* for this bucket.
5. In `.env`: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_STORAGE_BUCKET_NAME`,
   `AWS_S3_ENDPOINT_URL=https://<account id>.r2.cloudflarestorage.com`, `AWS_S3_CUSTOM_DOMAIN=pub-....r2.dev`.
6. `python manage.py upload_media`: copies every file the site uses to R2 under the same names (from `media/`, the
   seed folders, or Cloudinary while `CLOUDINARY_URL` is still in `.env`). Files already there are skipped.

- Files keep unique names (`file_overwrite=False`) and are cached by browsers for a year (`Cache-Control`).
- Without `AWS_S3_CUSTOM_DOMAIN` the bucket stays private and the site uses signed links (one hour).
- To go back to Cloudinary: `MEDIA_STORAGE=cloudinary`.
- The sample images are listed in `seed_media.json` (in Git) as `seed/...`; `python manage.py upload_seed_images`
  puts the local seed folders on the storage. Keep the image folders out of Git (they are in `.gitignore`).

## Scheduling showtimes (Edit Movie)

The **Showtimes** section at the bottom of **Edit Movie** (for users with `bookings.add_showtime`; the admin by default)
adds a movie's showings: choose the cinema and hall (Standard, IMAX or Suites), the first day, one or more start times
(`16:45, 19:30, 22:15`) and how many days to repeat them (up to 14). After **Add Movie** the admin is taken there.
- Two showings in the same hall need 150 minutes between them; no showing in the past or more than 60 days ahead.
- The coming showings are listed by day with their sold seats. One with sold or held seats can't be deleted.
- Customers book the showtimes of the next 7 days. `python manage.py seed_cinemas` still fills the halls with sample
  showtimes. The code is in `bookings/schedule.py`.

## The booking steps

1. **Showtime** `booking/movie/<id>/`: day tabs (7 days), filter by experience, every cinema with its halls and times.
2. **Seats** `booking/showtime/<id>/seats/`: the seat map with the screen, prices, taken seats, and **See your view in 3D**.
3. **Snacks** `booking/snacks/`: the menu (popcorn and drinks in Small / Medium / Large, snacks and sweets) and the deals.
   Adding and removing items updates the order without reloading the page (and works without JavaScript too).
4. **Your details** `booking/details/`: name, Saudi mobile number, email. *Continue to payment* holds the seats.
5. **Payment** `booking/payment/`: Moyasar's payment form (the card goes straight to Moyasar, never to this site),
   with the seat-hold countdown and *Cancel payment*. Moyasar sends the customer back to `booking/pay/<code>/return/`.
6. **E-ticket** `booking/ticket/<code>/`: shown once the payment was verified: PAID, one QR ticket per seat, the snacks.

**My Bookings** `booking/my/`: your account's bookings (upcoming and past), cancel an upcoming booking, and find a booking from another device with the booking code and the mobile number.

## Halls and prices (`bookings/layouts.py`)

| Experience | Rows | Seats per row | Seats | Price |
|---|---|---|---|---|
| Standard | A-G | 3 + 10 + 3 | 112 | A-E 39 SAR, F-G Premium 49 SAR |
| IMAX | A-J | 7 + 16 + 7 | 300 | 69 SAR |
| Suites | A-E | 2 + 4 + 2 (pods of two) | 40 | 150 SAR |

Row A is the closest to the screen. To change a layout or a price, change `EXPERIENCES` in `bookings/layouts.py`:
the seat map, the 3D hall and the prices all follow it.

## Snacks menu and deals (`food` app)

- 27 items: 4 popcorn flavours (Classic, Caramel, Cheese, Sweet & Salty) and 8 drinks (Pepsi, Mountain Dew, Orange,
  Red & Blue Berry Slush, Red Berry Cooler, Blueberry Smoothie, Lime Slush, Iced Tea) in 3 sizes, water, nachos, hot dogs,
  fries, nuggets, pretzel, Snickers, Kit Kat, M&M's, gummy bears, churros, sundae and sorbet.
- The photos are real photos from Wikimedia Commons (`food/seed_images/`, the source of each photo is in `SOURCES.json`).
- Deals (shown on the home page and in the snacks step): Couple (2 tickets + 2 popcorn + 2 drinks, -20%),
  Friends & Family (4 tickets + 4 popcorn + 4 drinks + 1 snack or sweet, -25%), Solo Treat (-15%) and Sweet Night (-15%).
  The best deal is applied by itself when the order has what it needs; **Add deal** adds the missing items.
- **Snacks** page `menu/`: the whole menu and the deals. Every card has **Edit** (name, prices, sizes, badge, photo),
  **Change photo** and **Delete**; **Add item** and **Add deal** at the top. A new photo replaces the old file.

## The 3D hall (`main/static/main/js/hall3d.js`)

- Built with Three.js from the same layout: stadium rows with real spacing, quilted leather recliners with cup holders
  (Premium rows with wood tray tables), acoustic wall panels, velvet curtains, wall sconces,
  wide screens (Standard 18 m and Suites 13 m, 2.39:1) and a 30 m curved IMAX screen from wall to wall,
  Suites sofa pods with warm light, wall lights, step lights, exit signs and the projector booth.
- The camera sits at eye height in the seat and flies smoothly from seat to seat (click a seat in 3D, in the mini map, or use the arrow keys).
- Drag to look around, scroll to zoom. The card shows the distance to the screen, how wide the screen looks, and the row height.
- **Play trailer**: an uploaded video is drawn on the screen itself (it follows the IMAX curve); a YouTube trailer is
  placed exactly on the screen with CSS3DRenderer. Both fill the wide screen without stretching and play with sound.
  All the hall lights fade off (house lights, wall lights, LED strips, step lights);
  pause it, or let it end, and the lights come back on.
- Add a trailer to any movie from **Edit Movie**: a YouTube link, or upload your own video file (MP4 or WebM, up to 200 MB).
  The uploaded file is used before the link. Tick **Clear** to remove it.
- **Trailers on the cloud:** every movie's trailer is a video file on Cloudflare R2 (django-storages), not a YouTube
  link. Put the videos in a folder named after each movie (`inception.mp4`, `the-dark-knight.mp4` ...) and run
  `python manage.py upload_trailers <folder or .zip>`: each file is uploaded to `classiccinema/movies/trailers/` and
  set as the movie's trailer (its YouTube link is removed). `--replace` uploads again.
  The files are H.264 + AAC MP4 with *faststart*, so they play in every browser (Safari / iPhone too) and start while
  they download. The **Movie Details** page shows the trailer in a big player (**Watch Trailer** at the top plays it):
  only the cover picture loads with the page, the video loads when you press play.


## The design

- Colours: a velvet & brass movie theater. Dark: deep plum `#140a15`, brass `#e6a93e`, velvet `#9b1b3d`, film-light text `#f6ead2`.
  Light: warm paper `#faf5ee`, ink `#1f0d14`, deeper brass `#c58a2c` (`main/static/main/css/light.css`).
  The home page's movie theater stays dark in both themes.
- Type: Big Shoulders Display (cinema marquee letters) for titles, Figtree for text. Icons: Bootstrap Icons.
- The sales chart colours (tickets / snacks) were checked for colour-blind safety in both themes.

## Apps

- `main`: home page, base.html (navigation, theme switch, footer), CSS, JavaScript, Three.js, error pages.
- `movies`: Movie (+ trailer), MovieImage (gallery), Review (linked to the user), moderation.
- `actors`: Actor.
- `bookings`: Cinema, Hall, Showtime, Booking, BookingSeat, BookingItem, the booking steps, the e-ticket email
  (`bookings/emails.py`), the dashboard numbers (`bookings/stats.py`).
- `food`: MenuItem, Offer, prices and the best deal (`food/pricing.py`).
- `accounts`: Profile, Bookmark, sign up / log in / profile, favorites, the Permissions page, the roles (`accounts/roles.py`).

## Known limitations

- The confirmation email is sent while the page waits (a second or two with Gmail); a task queue would send it in the background.
- Run `python manage.py reconcile_payments` regularly (cron) in production as a safety net for missed webhooks.
- Without cloud keys (`MEDIA_STORAGE=local`), uploads stay in the local `media` folder.
- A Cloudflare quick tunnel changes its address on every start: update the Moyasar webhook address each time.
- The site's text is in English.
