export default function PrivacyPage() {
  return (
    <main style={{ maxWidth: 720, margin: "2rem auto", padding: 16, fontFamily: "system-ui", lineHeight: 1.6 }}>
      <h1>Privacy Policy — TrendGen</h1>
      <p>Last updated: August 12, 2025</p>
      <p>
        TrendGen (trendgen.pro / app.trendgen.pro) helps creators generate and
        publish short-form videos and view their channel analytics. This policy
        explains what data we collect and how we use it.
      </p>

      <h2>1. Data We Collect</h2>
      <p>
        We process your email, workspace data, OAuth tokens (Meta/Instagram and
        Google/YouTube), and technical logs.
      </p>

      <h2>2. Google/YouTube API Services</h2>
      <p>
        TrendGen&apos;s use and transfer of information received from Google APIs
        adheres to the{" "}
        <a
          href="https://developers.google.com/terms/api-services-user-data-policy"
          target="_blank"
          rel="noopener noreferrer"
        >
          Google API Services User Data Policy
        </a>
        , including the Limited Use requirements.
      </p>
      <p>
        <strong>Data we access.</strong> With your explicit consent, we access
        your YouTube account using two scopes:{" "}
        <code>youtube.upload</code> (to publish videos to your channel on your
        behalf) and <code>youtube.readonly</code> (to read your channel
        statistics, such as subscriber count, views, and per-video metrics).
      </p>
      <p>
        <strong>How we use it.</strong> We use these permissions solely to
        publish videos that you create in TrendGen when you request it, and to
        display analytics for your own channel inside the app. We do not use
        YouTube data for advertising or any purpose unrelated to these features.
      </p>
      <p>
        <strong>Data sharing.</strong> We do not sell YouTube data and do not
        share it with third parties. We do not transfer this data to others
        except as required to provide the features above or to comply with law.
      </p>
      <p>
        <strong>Data protection.</strong> OAuth tokens are stored securely and
        transmitted over encrypted connections (HTTPS). Access is restricted to
        the functionality you enabled.
      </p>
      <p>
        <strong>Data retention and deletion.</strong> You can disconnect your
        YouTube account at any time in the app, which revokes access and deletes
        the stored tokens. You may also revoke access at{" "}
        <a
          href="https://myaccount.google.com/permissions"
          target="_blank"
          rel="noopener noreferrer"
        >
          Google Account permissions
        </a>
        . To request full data deletion, contact support@trendgen.pro.
      </p>

      <h2>3. Meta/Instagram Data</h2>
      <p>
        With your consent we access Meta/Instagram OAuth tokens to publish
        content to your connected accounts. This data is not sold or shared with
        third parties.
      </p>

      <h2>4. Data Retention &amp; Contact</h2>
      <p>
        We retain data only as long as needed to provide the service. To delete
        your data, contact support@trendgen.pro.
      </p>
    </main>
  );
}