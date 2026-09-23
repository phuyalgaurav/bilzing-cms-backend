"""Content for the local Everest Valley School demonstration tenant."""


SCHOOL_TENANT = {
    "key": "everest-valley-local",
    "name": "Everest Valley School",
    "host": "everest-valley-local.demo.localhost",
    "modules": [
        "website_pages", "media_library", "user_management", "settings",
        "blog", "events", "team_management", "document_management",
        "notifications", "gallery", "contact_management", "admissions",
        "student_management", "faq", "analytics",
    ],
    "theme": {
        "primary_color": "#b87916", "secondary_color": "#0b1f3a",
        "accent_color": "#f2bd55", "background_color": "#f4f7fb",
        "surface_color": "#ffffff", "text_color": "#10233f",
        "muted_text_color": "#5b687a", "border_color": "#d8e0ea",
        "border_radius": "0.15rem", "font_family": "Arial",
        "heading_font_family": "Georgia", "content_width": "1240px",
        "content_gutter": "clamp(20px, 4vw, 56px)",
        "presentation_style": "institutional",
    },
    "hero_style": "school",
    "media": [
        {
            "key": "campus-hero",
            "filename": "campus-hero.webp",
            "title": "Everest Valley campus",
            "alt": "Students walking through a contemporary school campus",
        },
        {
            "key": "learning-lab",
            "filename": "learning-lab.webp",
            "title": "Learning laboratory",
            "alt": "Students and a teacher collaborating on a renewable-energy model in a school laboratory",
        },
        {
            "key": "student-life",
            "filename": "student-life.webp",
            "title": "Student life on the school field",
            "alt": "Students spending time together and playing football on the school field",
        },
    ],
    "posts": [
        {
            "slug": "design-lab-opens-its-doors",
            "title": "Design lab opens its doors",
            "excerpt": "Students shared prototypes, experiments and works in progress during the first community design-lab morning.",
            "body": "Families joined students and teachers for a practical look at project work across science, technology and design.",
            "author": "Everest Valley School",
            "media_key": "learning-lab",
        },
        {
            "slug": "student-clubs-begin-a-new-term",
            "title": "Student clubs begin a new term",
            "excerpt": "Student-led sport, service and interest groups have begun meeting for the new term.",
            "body": "The programme gives students time to build skills, contribute to school life and try something outside the timetable.",
            "author": "Everest Valley School",
            "media_key": "student-life",
        },
        {
            "slug": "families-invited-to-open-morning",
            "title": "Families invited to open morning",
            "excerpt": "Prospective families can meet the school team, see learning spaces and ask questions about admissions.",
            "body": "The open morning includes a guided campus visit and time with the admissions team.",
            "author": "Everest Valley School",
            "media_key": "campus-hero",
        },
    ],
    "programmes": [
        {
            "slug": "early-years-primary",
            "name": "Early Years & Primary",
            "description": "Playful foundations, strong literacy and numeracy, and time to explore with confidence.",
            "programme_type": "school_stage",
            "award": "Primary school pathway",
            "requirements": "Age-appropriate readiness conversation with the admissions team.",
            "media_key": "learning-lab",
        },
        {
            "slug": "middle-school",
            "name": "Middle School",
            "description": "Interdisciplinary learning, thoughtful mentoring and practical projects that make ideas tangible.",
            "programme_type": "school_stage",
            "award": "Middle school pathway",
            "requirements": "Previous school records and a family conversation.",
            "media_key": "student-life",
        },
        {
            "slug": "senior-school",
            "name": "Senior School",
            "description": "Focused academic pathways, leadership opportunities and guidance for life after Grade 12.",
            "programme_type": "school_stage",
            "award": "Senior school pathway",
            "requirements": "Academic records and a conversation about pathway fit.",
            "media_key": "campus-hero",
        },
    ],
    "publications": [
        {
            "slug": "school-handbook",
            "name": "School handbook",
            "description": "A practical guide to the school day, community expectations and useful contacts.",
            "file_type": "PDF",
        },
        {
            "slug": "admissions-guide",
            "name": "Admissions guide",
            "description": "The steps, dates and information families need before applying.",
            "file_type": "PDF",
        },
    ],
    "staff": [
        {
            "name": "Maya Shrestha",
            "role": "Principal",
            "bio": "Leads the school community and works with families on a thoughtful, connected learning journey.",
            "media_key": "campus-hero",
        },
        {
            "name": "Arjun Rai",
            "role": "Head of Learning",
            "bio": "Supports teachers and students with practical, curious approaches to learning.",
            "media_key": "learning-lab",
        },
    ],
    "albums": [
        {
            "slug": "life-on-campus",
            "name": "Life on campus",
            "description": "A glimpse of learning, making and time together beyond the timetable.",
            "media_key": "student-life",
        },
    ],
    # These exact slugs were created by older versions of the local demo. Keep
    # cleanup explicit so reseeding never removes pages an editor created.
    "legacy_page_slugs": ["services"],
    "legacy_post_slugs": ["welcome-to-our-new-website"],
    "layout": {
        "pages": {
            "/": {"sections": [
                {"id": "hero", "type": "custom_hero", "title": "Learn deeply. Live fully.", "body": "A thoughtful school community for every stage of learning."},
                {"id": "welcome", "type": "rich_text", "title": "A school day built around curiosity", "body": "Everest Valley School is a fictional local demonstration site built with Bilzing CMS. It shows how a school can bring learning, admissions and community life together in one clear public experience.", "props": {"eyebrow": "Welcome to Everest Valley"}},
                {"id": "pathways", "type": "feature_grid", "title": "Learning that grows with every student", "body": "Three connected stages give families a clear view of the journey from first discoveries to graduation.", "props": {"items": [
                    {"title": "Early Years & Primary", "description": "Playful foundations, strong literacy and numeracy, and time to explore with confidence.", "href": "/admissions"},
                    {"title": "Middle School", "description": "Interdisciplinary learning, thoughtful mentoring and practical projects that make ideas tangible.", "href": "/admissions"},
                    {"title": "Senior School", "description": "Focused academic pathways, leadership opportunities and guidance for life after Grade 12.", "href": "/admissions"},
                ]}},
                {"id": "learning-image", "type": "image", "title": "Learning by making", "body": "Students test ideas together in spaces designed for science, technology, design and discussion.", "props": {"media_key": "learning-lab", "preset": "editorial_wide"}},
                {"id": "numbers", "type": "stats", "title": "One connected learning community", "body": "A coherent school journey, from first classroom experiences to graduation.", "props": {"items": [
                    {"value": "3", "label": "learning stages"},
                    {"value": "12", "label": "grade levels"},
                    {"value": "1", "label": "shared community"},
                ]}},
                {"id": "student-life", "type": "image", "title": "More than the timetable", "body": "Sport, clubs, friendship and shared responsibility give students room to discover where they belong.", "props": {"media_key": "student-life", "preset": "editorial_wide"}},
                {"id": "questions", "type": "faq", "title": "Questions families often ask", "body": "Start here, then speak with the admissions team for details specific to your child.", "props": {"items": [
                    {"question": "Which year groups does the school serve?", "answer": "This demonstration site presents a complete pathway from Early Years through Grade 12."},
                    {"question": "Can families visit before applying?", "answer": "Yes. Use the contact form to request a conversation or campus visit."},
                    {"question": "How do applications begin?", "answer": "Review the admissions page, then complete the short online application form."},
                ]}},
                {"id": "admissions-cta", "type": "cta", "title": "Find the right place to begin", "body": "Explore the learning stages, understand the process and send an application when your family is ready.", "props": {"eyebrow": "Admissions", "href": "/admissions", "label": "Explore admissions", "conversion": "school-admissions-cta"}},
            ]},
            "/about": {"show_read": False, "sections": [
                {"id": "about-intro", "type": "rich_text", "title": "A grounded, ambitious place to learn", "body": "Everest Valley School is a fictional demonstration tenant for Bilzing CMS. The experience is built around a simple belief: students do their best work when they feel known, challenged and connected to the life around them.", "props": {"eyebrow": "Our school"}},
                {"id": "values", "type": "feature_grid", "title": "What shapes the school day", "props": {"items": [
                    {"title": "Curiosity", "description": "Questions are treated as the beginning of serious learning."},
                    {"title": "Craft", "description": "Students revise, practise and take pride in work made with care."},
                    {"title": "Community", "description": "Learning includes listening, contributing and caring for shared spaces."},
                ]}},
                {"id": "about-image", "type": "image", "body": "Purpose-built learning spaces support collaboration, independent study and hands-on work.", "props": {"media_key": "learning-lab", "preset": "editorial_wide", "alt": "A collaborative school science and design class"}},
                {"id": "about-cta", "type": "cta", "title": "Come and see the school day", "body": "A conversation and campus visit are the best way to decide whether a school feels right.", "props": {"href": "/contact", "label": "Request a visit"}},
            ]},
            "/admissions": {"sections": [
                {"id": "admissions-intro", "type": "rich_text", "title": "A clear path from first question to first day", "body": "Choose the learning stage that fits your child, speak with the admissions team and submit the essential information through the secure application form.", "props": {"eyebrow": "Admissions"}},
                {"id": "admissions-steps", "type": "feature_grid", "title": "How the process works", "props": {"items": [
                    {"title": "Start a conversation", "description": "Tell the admissions team about your child and what your family is looking for."},
                    {"title": "Visit and explore", "description": "Meet educators, see learning spaces and ask the questions that matter to you."},
                    {"title": "Submit an application", "description": "Share the required details online so the school can guide the next step."},
                ]}},
                {"id": "application", "type": "admission_form", "title": "Apply to Everest Valley", "body": "Complete the available fields below. This local demo stores submissions in the tenant-scoped CMS database.", "props": {"submit_label": "Send application"}},
            ]},
            "/student-life": {"sections": [
                {"id": "life-intro", "type": "rich_text", "title": "Belong, contribute and try something new", "body": "A full school experience makes space for sport, music, clubs, service and the everyday friendships that shape growing up.", "props": {"eyebrow": "Student life"}},
                {"id": "life-image", "type": "image", "props": {"media_key": "student-life", "preset": "editorial_wide", "alt": "Students socialising and playing football after class"}},
                {"id": "life-grid", "type": "feature_grid", "title": "Life beyond lessons", "props": {"items": [
                    {"title": "Sport & movement", "description": "Regular activity, team sport and open recreation build healthy habits."},
                    {"title": "Arts & performance", "description": "Students develop confidence through making, rehearsing and sharing creative work."},
                    {"title": "Clubs & service", "description": "Student-led groups turn interests into practical contributions to the community."},
                ]}},
            ]},
            "/news": {"sections": [
                {"id": "news-intro", "type": "rich_text", "title": "Stories from the school community", "body": "This demonstration page is ready for the Blog and News module. Editors can publish announcements, classroom stories and community updates from Bilzing Admin.", "props": {"eyebrow": "News & stories"}},
                {"id": "news-cards", "type": "news", "resource": "posts", "title": "From around campus"},
            ]},
            "/contact": {"sections": [
                {"id": "contact-intro", "type": "rich_text", "title": "Talk with the school team", "body": "Ask about admissions, arrange a visit or send a general question. Messages are routed into the tenant's inquiry workflow.", "props": {"eyebrow": "Contact"}},
                {"id": "contact-form", "type": "contact", "title": "Send an inquiry", "body": "Share a few details and the appropriate team can follow up.", "props": {"submit_label": "Send inquiry"}},
            ]},
            # The modules stay enabled in Admin, but empty generic capability
            # routes must not leak into this authored school website. Editors
            # can deliberately enable a route when real content is ready.
            "/newsletter": {"enabled": False},
            # The authored /news page owns the listing presentation. The
            # generated Blog feature keeps its detail resolver, but follows
            # the public vocabulary chosen by this tenant.
            "/blog": {
                "public_path": "/news",
                "title": "News",
                "description": "Stories and updates from the school community.",
            },
            "/blog/authors": {"enabled": False},
            "/blog/categories": {"enabled": False},
            "/team/departments": {"enabled": False},
            "/careers": {"enabled": False},
            "/gallery/albums": {"enabled": False},
            "/portfolio": {"enabled": False},
            "/events": {"enabled": False},
            "/faqs": {"enabled": False},
            "/faqs/categories": {"enabled": False},
            "/notices": {"show_in_navigation": True, "navigation_label": "Notices"},
            "/publications": {"show_in_navigation": True, "navigation_label": "Publications"},
        }
    },
    "page_titles": {
        "home": "Home", "about": "About", "admissions": "Admissions",
        "student-life": "Student Life", "news": "News", "contact": "Contact",
        "notices": "Notices", "publications": "Publications",
    },
    "navigation": [
        {"label": "Home", "href": "/"}, {"label": "About", "href": "/about"},
        {"label": "Admissions", "href": "/admissions"},
        {"label": "Student Life", "href": "/student-life"},
        {"label": "News", "href": "/news"}, {"label": "Notices", "href": "/notices"},
        {"label": "Publications", "href": "/publications"}, {"label": "Contact", "href": "/contact"},
    ],
}


def school_hero():
    return {
        "mode": "custom", "height": 720, "sdk_version": "1",
        "cta_label": "Begin your application", "cta_href": "/admissions",
        "source": '''const Hero = () => {
  const [opening, setOpening] = React.useState(false);
  const [photo, setPhoto] = React.useState(null);
  React.useEffect(() => { bilzing.media.get("hero_primary").then(setPhoto).catch(() => undefined); }, []);
  const apply = () => { setOpening(true); bilzing.analytics.track("school_hero_admissions"); bilzing.cta.activate(); };
  const explore = () => { bilzing.analytics.track("school_hero_student_life"); bilzing.navigation.go("/student-life"); };
  return <main className="school-hero"><section className="school-hero-copy">
    <p className="school-kicker">Everest Valley School · Early Years to Grade 12</p>
    <h1>Learn deeply.<br/>Live fully.</h1>
    <p className="school-lede">A thoughtful school community where strong foundations, practical discovery and meaningful relationships help every learner move forward.</p>
    <div className="school-actions"><button id="hero-action" onClick={apply}>{opening ? "Opening admissions…" : "Begin your application"}</button><button className="school-secondary" onClick={explore}>Explore student life</button></div>
  </section><section className="school-photo">{photo?.url ? <img src={photo.url} alt={photo.alt || ""} /> : <div className="school-photo-placeholder" aria-hidden="true" />}</section></main>;
};
const style = document.createElement("style");
style.textContent = `*{box-sizing:border-box}body{margin:0}.school-hero{min-height:720px;display:grid;grid-template-columns:minmax(0,1.05fr) minmax(360px,.95fr);overflow:hidden;background:#0b1f3a;color:#fff;font-family:Arial,sans-serif}.school-hero-copy{display:flex;min-width:0;flex-direction:column;justify-content:center;padding:clamp(48px,7vw,110px)}.school-kicker{margin:0;color:#f2bd55;font-size:12px;font-weight:800;letter-spacing:.18em;text-transform:uppercase}.school-hero h1{max-width:820px;margin:22px 0;font:600 clamp(3.6rem,7.5vw,7.4rem)/.9 Georgia,serif;letter-spacing:-.055em}.school-lede{max-width:630px;margin:0 0 34px;color:#cbd5e1;font-size:clamp(1rem,1.5vw,1.22rem);line-height:1.65}.school-actions{display:flex;flex-wrap:wrap;gap:12px}.school-actions button{min-height:52px;padding:0 22px;border:1px solid #f2bd55;background:#f2bd55;color:#0b1f3a;font-weight:800;cursor:pointer}.school-actions .school-secondary{border-color:rgba(255,255,255,.4);background:transparent;color:#fff}.school-photo{position:relative;min-width:0;min-height:520px;overflow:hidden}.school-photo:after{position:absolute;inset:0;background:linear-gradient(90deg,rgba(11,31,58,.34),transparent 45%);content:""}.school-photo img,.school-photo-placeholder{width:100%;height:100%;display:block;object-fit:cover}.school-photo-placeholder{background:linear-gradient(135deg,#17385d,#0b1f3a)}@media(max-width:780px){.school-hero{grid-template-columns:1fr}.school-hero-copy{min-height:500px;padding:48px 24px}.school-photo{min-height:360px}.school-hero h1{font-size:clamp(3.3rem,17vw,5rem)}}`;
document.head.appendChild(style);
render(<Hero />);''',
    }
