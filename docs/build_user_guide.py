"""Build the MudhoTech user guide from maintained, screen-checked instructions."""
from pathlib import Path
import os
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer,
    PageBreak, Image, KeepTogether, ListFlowable, ListItem, CondPageBreak)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parents[1]
ILLUSTRATED = os.environ.get('MUDHO_GUIDE_ILLUSTRATED') == '1'
OUT = ROOT / 'output' / 'pdf' / ('MudhoTech_Illustrated_System_User_Guide_Updated.pdf' if ILLUSTRATED else 'MudhoTech_Premium_School_User_Guide.pdf')
OUT.parent.mkdir(parents=True, exist_ok=True)
BLUE = colors.HexColor('#0466c1')
NAVY = colors.HexColor('#123151')
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name='CoverTitleX', fontName='Helvetica-Bold', fontSize=29, leading=35, textColor=NAVY, alignment=TA_CENTER, spaceAfter=16))
styles.add(ParagraphStyle(name='CoverSubX', fontSize=13, leading=19, textColor=BLUE, alignment=TA_CENTER, spaceAfter=12))
styles.add(ParagraphStyle(name='SectionX', fontName='Helvetica-Bold', fontSize=17, leading=21, textColor=NAVY, spaceBefore=8, spaceAfter=10, keepWithNext=True))
styles.add(ParagraphStyle(name='SubX', fontName='Helvetica-Bold', fontSize=11, leading=15, textColor=BLUE, spaceBefore=9, spaceAfter=5, keepWithNext=True))
styles.add(ParagraphStyle(name='BodyX', fontSize=9.5, leading=14, textColor=colors.HexColor('#25364a'), spaceAfter=7))
styles.add(ParagraphStyle(name='SmallX', fontSize=8, leading=11, textColor=colors.HexColor('#596c80'), spaceAfter=5))
styles.add(ParagraphStyle(name='TocX', fontSize=10, leading=15, leftIndent=0, firstLineIndent=0, spaceBefore=2))

class Guide(BaseDocTemplate):
    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph) and flowable.style.name == 'SectionX' and flowable.getPlainText() != 'Contents':
            text = flowable.getPlainText()
            key = 'section-%s' % self.seq.nextf('heading')
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=0, closed=False)
            self.notify('TOCEntry', (0, text, self.page, key))

def footer(canvas, doc):
    if doc.page == 1:
        return
    canvas.setStrokeColor(colors.HexColor('#d8e4ef'))
    canvas.line(19*mm, 18*mm, 191*mm, 18*mm)
    canvas.setFont('Helvetica', 8)
    canvas.setFillColor(colors.HexColor('#60758a'))
    canvas.drawString(19*mm, 13*mm, 'MUDHOTECH PREMIUM SCHOOL  |  USER GUIDE')
    canvas.drawRightString(191*mm, 13*mm, str(doc.page))

doc = Guide(str(OUT), pagesize=(210*mm, 297*mm), leftMargin=19*mm, rightMargin=19*mm,
            topMargin=19*mm, bottomMargin=23*mm, title='MudhoTech Premium School - User Guide', author='MudhoTech Solutions')
frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id='normal', leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
doc.addPageTemplates(PageTemplate(id='all', frames=[frame], onPage=footer))
story = []
FIGURES = {
 '1. Getting started and signing in': [('01-login', 'Sign in with your own account credentials.')],
 '2. Initial school setup': [('06-settings', 'Academic Years & Terms: review the current school period.'), ('07-classes', 'Class Levels & Sections: establish the classes used in other workflows.')],
 '3. Dashboard, analytics and assistant': [('02-dashboard', 'Dashboard: school context, summary measures and navigation.'), ('03-assistant', 'Knowledge assistant: choose a topic or ask a question.')],
 '4. Front desk and learner administration': [('31-helpdesk', 'Front Desk: a summary of open front-office items.'), ('04-learners', 'Learners: find a learner or open the admission form.'), ('05-admission', 'Admit a learner: example of the available identity fields.')],
 '5. Academics and attendance': [('08-attendance', 'Learner Attendance: select the class and date before taking the register.')],
 '6. Homework and learning resources': [('09-homework', 'Homework: use Set homework to open the assignment form.'), ('11-downloads', 'Manage Downloads: enter details, select a file and choose its audience.')],
 '7. Examinations and report cards': [('12-exams', 'Examinations: create or select an exam to work with its papers and marks.')],
 '8. Fees, invoices, payments and statements': [('13-invoices', 'Invoices: search or use Raise invoices and Receive payment.'), ('14-receipts', 'Receipts: locate recorded payments and print them.'), ('15-statements', 'Statements: search for the learner whose account you need to review.')],
 '9. Finance and trading': [('21-finance', 'Trial Balance: select the reporting dates and examine ledger totals.')],
 '10. Staff, payroll and leave': [('22-staff', 'Staff: review the register or open the staff onboarding form.')],
 '11. Library, inventory and uniforms': [('23-library', 'Library Loans: inspect lending activity.'), ('24-inventory', 'Inventory Stock: select a store and review stock on hand.')],
 '12. Boarding, transport, medical and activities': [('26-transport', 'Transport Roll: choose a route and date for the register.'), ('27-medical', 'Medical Alerts: authorised staff can review or raise an alert.'), ('28-discipline', 'Incidents: record factual information using the form.')],
 '13. Certificates and ID cards': [('16-designs', 'Designs: define certificate wording or an ID-card design.'), ('17-issue', 'Issue Documents: choose the document kind, design and recipient.'), ('18-register', 'Issue Register: find issued documents and use the available actions.')],
 '14. Messaging, website and downloads': [('29-messages', 'My Messages: read messages addressed to your account.')],
 '15. Reports, exporting and printing': [('20-reports', 'Reports: choose a report and review available filters and exports.')],
 '16. Administration, roles and security': [('30-admin', 'User Accounts: administrators can manage individual accounts.')],
}
def p(text, style='BodyX'): return Paragraph(escape(text), styles[style])
def section(title):
    story.append(CondPageBreak((115 if ILLUSTRATED and FIGURES.get(title) else 50)*mm))
    story.append(Paragraph(escape(title), styles['SectionX']))
    if ILLUSTRATED:
        for filename, caption in FIGURES.get(title, []):
            image = ROOT / 'docs' / 'guide_screenshots' / (filename + '.png')
            if image.exists():
                story.append(KeepTogether([Image(str(image), width=165*mm, height=93*mm, kind='proportional'), p('Screen example - ' + caption, 'SmallX'), Spacer(1, 3*mm)]))
def sub(title):
    story.append(CondPageBreak(35*mm))
    story.append(Paragraph(escape(title), styles['SubX']))
def body(text): story.append(p(text))
def steps(items):
    story.append(ListFlowable([ListItem(p(item), leftIndent=3) for item in items], bulletType='1', start='1', leftIndent=17, bulletFontName='Helvetica-Bold', bulletFontSize=9, spaceAfter=7))
def bullets(items):
    story.append(ListFlowable([ListItem(p(item), leftIndent=3) for item in items], bulletType='bullet', leftIndent=15, bulletFontSize=7, spaceAfter=7))

logo = ROOT / 'frontend' / 'public' / 'mudhotech-logo.png'
story += [Spacer(1, 30*mm), Image(str(logo), width=65*mm, height=65*mm, kind='proportional'), Spacer(1, 9*mm),
          p('Premium School\nManagement System', 'CoverTitleX'), p('Illustrated user guide' if ILLUSTRATED else 'Complete user guide', 'CoverSubX'),
          p('Daily workflows, module reference and administrator guidance', 'CoverSubX'), Spacer(1, 18*mm),
          p('Updated for the current system build | 17 November 2026', 'SmallX'),
          p('Access to pages and actions depends on your assigned role. This guide describes available screens; it is not a production acceptance certificate.', 'SmallX'), PageBreak()]
section('Contents')
toc = TableOfContents(); toc.levelStyles = [styles['TocX']]; story.append(toc); story.append(PageBreak())

if ILLUSTRATED:
    section('How the school workflows connect')
    body('The images show an isolated demonstration environment with sample or empty records. Your school name, values, permissions and available actions may differ. Some images predate the newest workflows; use the written steps for current controls. The images do not show every state or form.')
    sub('The usual operating sequence')
    steps(['Set up school details, academic year and term, classes, subjects, users and role permissions.', 'Admit learners, connect guardians where available, and place learners in the correct class and year.', 'Set subject allocations and timetables; take attendance, set homework and share learning materials.', 'Configure fee structures; raise invoices; receive and allocate payments; reconcile receipts and learner statements.', 'Create exams, enter and review marks, release results and produce report cards.', 'Issue certificates and ID cards; use reports and analytics; reconcile, review and print approved outputs.'])
    body('Library lending, stock, uniforms, boarding, transport, staff and medical care rely on the same core records and permissions. The following sections identify the menu path and checks for each area.')

section('1. Getting started and signing in')
body('MudhoTech Premium School brings school administration, teaching, finance and support operations into one workspace. The menu is tailored to your permissions, so your view may differ from a colleague\'s.')
steps(['Open the school address supplied by your administrator. On the local installation, use http://localhost:3000 on the same computer.', 'Enter your assigned username and password and select Sign in. Use the credentials issued to you; this guide does not contain passwords.', 'If prompted to change your password, complete that step before continuing. Keep the new password private.', 'Use the profile/account menu to review your account, change your password and sign out when finished.'])
sub('Forgotten password or access problems')
body('Use Forgot password on the sign-in page and follow the instructions provided. Reset delivery depends on the school email configuration. If no message arrives, or your account is inactive or locked, contact your administrator. Do not share your password or reset link.')
sub('The workspace')
body('The sidebar groups pages by function. Search the navigation to find an authorised page quickly; expand a section to see its links. The dashboard shows a summary and shortcuts. Use page filters, search, pagination, refresh and retry controls where provided. A missing menu item usually means your role does not have access; ask an administrator rather than sharing another person\'s account.')
body('Many changes require a current academic year, term, class, enrolment or other prerequisite. Check the selected context and any validation message before saving. Some lists are read-only and their records are created in a related workflow.')
sub('Role portals')
body('After sign-in, the portal home reflects the account role and its permissions. A person with several recognised staff roles can switch portal homes, while their access remains governed by the permissions granted to the account. Students see their own linked record; guardians see only their linked children. Teachers, librarians, HR, finance and other staff use the actions available to their roles. Not every role workflow has completed browser testing.')

section('2. Initial school setup')
body('An administrator should prepare the foundation before staff enter live transactions. Record the school\'s policies and agree the order and authorisation for each step.')
steps(['Settings > School Profile: review the school identity and contact information used by the system.', 'Settings > Academic Years & Terms: create or review the relevant year and terms and set the current context.', 'Settings > Grading Scales: check grade boundaries before results are released.', 'Academics > Class Levels and Subjects: establish the class and subject structure, then review Allocations and Timetable.', 'Settings > Currencies and Exchange Rates: enter the approved currencies and rates. Review Document Numbering and Channels & Notifications with the responsible staff.', 'Administration > Roles & Permissions and Users: assign each person an individual account with only the access needed for their duties.'])
body('Before using real data, reconcile the initial records, test permissions, verify a recoverable backup and complete school acceptance checks. Financial and examination setup should be reviewed by the responsible staff.')

section('3. Dashboard, analytics and assistant')
sub('Dashboard and analytics')
body('Dashboard > Overview presents the current school context, available measures and shortcuts. Figures depend on the data recorded and on your permissions. Analytics > School Dashboard lets authorised users select a period and a series. Read the dates and units shown beside the chart; no data means no matching information is available, not necessarily a zero. Trends and Attendance vs Performance offer further analysis for permitted users.')
sub('Knowledge assistant')
steps(['Open the knowledge assistant from the top bar.', 'Choose a suggested topic or type a question. Ask a follow-up to keep the context of the current conversation.', 'Follow a suggested page link when available. Clear the conversation using the panel control when finished.'])
body('Built-in guide mode answers from curated, permission-filtered product guidance. Optional AI mode must be enabled by an administrator and uses a server-side API key; it may incur provider charges. When enabled, your question and up to four earlier questions are sent to the provider with matching product guidance. Do not enter private learner, staff, medical or financial information. The assistant cannot access school records or perform changes; verify important answers.')

section('4. Front desk and learner administration')
sub('Help Desk')
body('Help Desk includes Front Desk, Admission Enquiries, Complaints, Visitor Book and Calls & Post. Open the relevant register, search existing entries before creating another, enter the details requested on the form and save. Use the available status or follow-up controls to manage open matters, and review the record before closing it. Front Desk is a summary of the information available to your role.')
sub('Learners, guardians and enrolment')
steps(['Open Learners > All Learners. Search by name or admission number before adding or opening a learner.', 'Choose Admit learner and complete the available identity fields. Leave the admission number blank to allocate the next one, if appropriate; review whether to create a portal login before saving.', 'Open the learner record to review available details and related actions. Use available guardian and enrolment workflows to connect the family and place the learner in the correct academic year and class.', 'Use Guardians and Enrolment to inspect and filter the registers. These lists may be read-only; create or update records through the related learner workflow where offered.'])
body('Retain historical records when a learner leaves; follow the school\'s authorised status procedure rather than deleting records to correct a roll. Confirm current enrolment before expecting a learner on attendance, homework or billing lists.')
sub('Create learner and guardian portal accounts')
steps(['An administrator first admits the learner and records the correct guardian link. Review the link before allowing access to a fee statement.', 'Open the learner record or Guardians register and use the portal-login action for an active person who does not already have an account. Enter an approved temporary password and create the account.', 'Give the temporary credentials to the person through the school\'s approved private process. On first sign-in the account must change its password.', 'The student opens their personal portal to see linked learning information. A guardian opens the linked child\'s portal for timetable, homework, released report cards and the fee statement. Administrators can reset an existing account instead of creating a duplicate.'])

section('5. Academics and attendance')
sub('Classes, subjects and timetable')
body('Use Academics > Class Levels and Subjects to review the school structure. In Allocations, associate the appropriate class, subject and teacher where available. Use Timetable to review and maintain scheduled periods. Verify year, class, subject and staff selections before saving; check for scheduling conflicts before sharing a timetable.')
sub('Mark learner attendance')
steps(['Open Attendance > Learner Attendance and select the required date and class or register context.', 'Review the learners displayed and mark their attendance using the available options.', 'Save the register. Reopen the same date and class to check it; correct an entry and save again when required.', 'Use Attendance Report to review the selected period and filters. Investigate unexpected totals before using them for decisions.'])
body('Use Staff Attendance to select the date, mark staff and save. A saved day can be corrected by editing and saving the same register. Any absence notifications depend on the configured notification channels and recipient details.')

section('6. Homework and learning resources')
sub('Set and evaluate homework')
steps(['Confirm a current academic year is set and the class and subject are available. Open Homework > Homework.', 'Choose Set homework. Select the class and subject; enter a title, instructions and due date. Add the optional attachment when needed and save. The screen allows one document, image or archive up to 25 MB.', 'Open the assignment from the list to review its instructions and download its attachment.', 'On the assignment detail page, record each learner\'s completion/evaluation and optional remarks, then save. Reload to confirm the recorded result.'])
sub('Submit and review learner work')
steps(['A student opens their portal, selects their own record and opens Homework history. For an assignment that permits submission, open Submit homework.', 'Enter a written answer, attach a supported file, or provide both, then submit. The system accepts one submission for each assignment; replacement or resubmission is not currently available.', 'The allocated subject teacher opens the assignment, reviews the submitted answer or file and saves an evaluation. The student can revisit the assignment to see the recorded status.'])
body('Late work is accepted. Browser upload and download behaviour, school policy and file access should be verified for each intended role. Avoid including information that should not be shared with the audience.')
sub('Share notes, pictures, documents and textbooks')
steps(['Open Download Center > Manage Downloads if your role is authorised to manage content.', 'Use the upload/share form, provide the requested description and audience, choose the file and save.', 'Check the sharing settings and confirm an intended recipient can see and download it from Files Shared With Me. Use Usage where available to review downloads.', 'To access a shared resource, open Files Shared With Me, find the item and use its download action.'])
body('Share only materials the school has permission to distribute. Availability depends on audience and access rights. The guide does not claim that all formats, very large books or all browser downloads have been verified.')

section('7. Examinations and report cards')
steps(['Open Examinations > Exams and select or create the relevant exam using the available controls.', 'Review its year, class, papers and subject information. Open the exam to enter and check marks and absence information.', 'Have an authorised person review the results and use the release action when the school is ready to publish them.', 'Open Report Cards, choose the required learner and released examination, and review the card. Use available print controls or the browser print function.'])
body('A report card requires a released examination. Absence is recorded separately from a score of zero and is not counted as a zero in the percentage. Confirm grade scales, learner enrolment, subject allocations and the result against the school\'s source records before release.')

section('8. Fees, invoices, payments and statements')
sub('Prepare and raise fees')
steps(['Confirm the current year, term, classes, learner enrolments, currency and approved prices.', 'Open Billing > Fee Structure, select the year and review or maintain the appropriate class and term prices.', 'Open Billing > Invoices and use the available action to raise invoices for the class from the fee structure. Check the term, learners and charges before confirming.', 'Find an invoice by number, learner or admission number. Open its available actions to inspect or print it.'])
body('An invoice copies its fee structure at the time it is raised. Later price changes do not rewrite that invoice. Follow the school\'s correction procedure rather than assuming a price edit will change historical charges.')
sub('Receive payments and print')
steps(['From the appropriate invoice/payment action, select the learner and enter the payment details, amount, method and date requested. Review currency and allocations before confirming.', 'Record the payment once and note its receipt number. If the result is uncertain, search the receipt register before trying again to avoid a duplicate.', 'Open Billing > Receipts, search by receipt number, learner or admission number, and choose Print for the matching payment.', 'For a learner statement, open Billing > Statements, search for the learner by name or admission number, select the result and choose Print statement.', 'Use Outstanding Fees to review balances and filter by class where required. Reconcile invoices, allocations, receipts and bank records before following up a balance.'])
body('The browser print dialog can print to a printer or save to PDF if supported by that browser. Check the preview, page size and totals first. Print layout and physical output still require school acceptance testing.')
sub('Online payment review')
body('Paynow and EcoCash checkout is not yet available to families. The callback and optional settlement switches are disabled by default until the merchant account, currency and sandbox checks are complete. If an authorised finance user sees an alert on Receipts, open Billing > Online Payment Review and compare the reference, status and amount with Paynow and the school accounts. Disputed, refunded or conflicting updates do not automatically reverse a receipt. A complete resolution process is still being developed.')

section('9. Finance and trading')
sub('Ledger, periods and reconciliation')
body('Finance > Chart of Accounts is the account structure. Fiscal Periods controls the periods used for accounting. Use Journal for authorised ledger entries, Cash Book for cash transactions and Trial Balance to review debits and credits. Confirm dates, accounts, descriptions and amounts before posting. Follow the school\'s approval process for sensitive actions and period closure.')
body('In Bank Reconciliation select the relevant account and statement context, review the transactions and mark matching lines using the controls provided. Check the summary and investigate differences; completion is refused until the difference is zero. The current screen does not provide an unclear-line control, so seek an administrator\'s help for a wrongly cleared item.')
sub('Customers and suppliers')
body('Customers & Suppliers > Partners maintains or lists trading counterparties. Trade Invoices records their invoices; Receipts & Payments provides the settlement register. Check the counterparty, invoice, amount and date before recording a settlement. The settlements list can be read-only; follow the relevant transaction workflow.')
sub('Fleet and fixed assets')
body('Fleet provides Vehicles and Vehicle Expenses for maintaining vehicle details and related costs. Fixed Assets provides Asset Register, Depreciation and Disposals. Record and check acquisitions in the register, review depreciation for the relevant period and use the asset workflow for authorised disposal. The disposal register is a historical list. Reconcile financial effects with the ledger and school policy.')

section('10. Staff, payroll and leave')
body('Staff & Payroll > Staff is the staff register; search and open a person to review their details. Use individual accounts and limit personal information to authorised staff. Attendance > Staff Attendance holds daily attendance; Staff & Payroll > Leave holds leave records.')
sub('Record leave and individual entitlements')
steps(['Open Leave. An authorised HR user can choose Leave types to add a paid or unpaid type and its default yearly entitlement.', 'Choose New leave request, find the active employee, select the type and dates, and enter a reason or a half-day amount when needed. Submit separate requests for different calendar years.', 'Review pending requests and approve or reject them using the available permissions. Search by employee name or number and change the status filter to find previous decisions.', 'Choose Individual entitlements to find an employee, year and leave type. Review approved and remaining days, then enter the total annual allowance. The system will not accept an allowance below already approved leave.'])
body('Review historic leave and the school\'s policy before changing defaults. Archived-staff reconciliation and the new entitlement form still need school acceptance testing.')
steps(['Before a payroll run, verify staff records, the pay period, approved leave and the school\'s payroll settings.', 'Open Payroll, choose the relevant period and use the available run controls. Review each result and any deductions before taking an approval or finalisation action.', 'Resolve discrepancies with the payroll officer and retain the supporting records according to school policy.'])
body('Payroll and tax rules vary. The school must confirm its configuration and calculations with its payroll specialist before relying on a run.')

section('11. Library, inventory and uniforms')
sub('Library')
steps(['Open Library > Catalogue to search for a title or add a book and its physical copy count.', 'Open Library > Members and register an existing learner or staff member with a library card number and borrowing limit.', 'Open Library > Loans, find the member and book, review the due date and issue the book. Record a return when it comes back.', 'If a loaned copy is lost, use the lost action after checking the record. The copy count falls so that the lost copy is not offered for lending again. Reconcile any older losses with the physical catalogue.'])
sub('Inventory')
body('Inventory > Items lists items, Stock shows stock position, and Item Issues records issues. Use the appropriate stock action to record receipts or movements and the issue workflow to record items given out. Check the item, quantity, destination and date before confirming; compare the resulting stock with physical counts. Items is a register and may be read-only.')
sub('Uniforms')
body('Uniforms > Catalogue holds the products; Stock shows stock, Point of Sale handles sales, and Accounts shows balances. Check the product, size, quantity, learner and price at the point of sale before completing a transaction. Review the account and stock movement afterwards, and follow the school\'s return or correction policy.')

section('12. Boarding, transport, medical and activities')
sub('Dormitory and transport')
body('Dormitory > Hostels & Rooms defines boarding accommodation; Allocations connects boarders to rooms; Boarder Roll provides a register. Review room and learner details before allocating. Transport > Routes & Buses defines transport options; Allocations assigns learners; Transport Roll shows the register. Check capacity, effective dates and current enrolment before confirming changes.')
sub('Medical')
body('Medical Alerts, Health Records and Access Log have separate permission controls. Search for a learner by name or admission number before opening a history, recording a consultation or raising an alert. Read-only alert users see severe alerts for their current assigned learners; clinical details require separate permission. Clinical reads are recorded in the access log. Follow the school\'s confidentiality and incident procedures.')
sub('Sport and discipline')
body('Sport > Teams maintains team information and Team Sheet displays the relevant roll. Discipline > Incidents records incidents and Incident Log provides a report. Enter accurate dates and factual details, limit access to authorised staff and follow the school\'s review process.')

section('13. Certificates and ID cards')
sub('Create a design')
steps(['Open Certificates > Designs. For a certificate, enter a name, intended audience and wording; use only placeholders supported by the screen, then save.', 'For an ID card, enter the design name, card title, audience, header colour and validity period, and select the fields to print. Save the design.', 'Review the design and recipient data before issuing. This is a basic template and field selector, not an unrestricted drag-and-drop designer.'])
sub('Issue, reprint or revoke')
steps(['Open Certificates > Issue Documents. Choose the kind, design, learner or staff member and issue date.', 'Use the available preview and issue actions, and review the serial and wording recorded for the issued document.', 'Print from the issued item or search Certificates > Issue Register by kind and dates to find it again.', 'If a document must be withdrawn, use the authorised revoke action and enter the reason. Follow school policy for replacement.'])
body('Newly issued documents retain a snapshot of their wording or card details. Older cards created before snapshots may not have saved details for reprinting. Verify paper size, card dimensions, alignment and physical prints in a normal browser before production use.')

section('14. Messaging, website and downloads')
body('Messages > My Messages shows your inbox; Notice Board shows announcements available to you. Authorised users can use Email & SMS to prepare campaigns. Review recipients and message content before sending. Delivery depends on configured channels and recipient contact details; check the delivery status where available rather than assuming delivery.')
body('Website > Pages lets authorised staff manage website content; distinguish draft and published content and preview or check the public page after publishing. Website > Messages holds website contact submissions for review. Apply school moderation and privacy practices when replying through approved channels.')
body('Download Center separates files shared with you from management and usage screens. Managers should check the intended audience after sharing, and recipients should report missing or inaccessible resources to the school administrator.')

section('15. Reports, exporting and printing')
steps(['Open Reports > All Reports and choose an available report, or go directly to Financial Statements, Cash Flow, Asset Listings or Asset Impairments.', 'Set the period and other filters. Review the displayed dates, currency and scope and reconcile totals to the underlying records.', 'Use the report\'s export or print action when offered. A general browser print action may also print the current page; check the preview before saving or printing.', 'Store exported files securely and share them only with people authorised to receive the information.'])
body('Report availability and export options differ by screen and permission. The financial statement pack is also linked from Finance > Statements. Realistic multi-page output, printer settings and school-data reconciliation remain to be verified.')

section('16. Administration, roles and security')
body('Administration > Users manages accounts; Roles & Permissions defines role access; Audit Log provides an activity record for authorised administrators. Create individual accounts, apply the minimum required access, and review permissions when duties change. A role can grant viewing without granting creation, editing, approval or other actions. Test access using a representative user account after changes.')
body('Protect access to sensitive areas including medical information, payroll, learner details and finance. Review the audit log and disable access promptly when a person leaves or changes role. Do not expose server keys, backups, passwords or reset links to other users.')
sub('Notification and AI configuration')
body('Settings > Channels & Notifications holds channel settings where authorised. A technical administrator must configure and test any external email/SMS provider. To enable the optional AI connection, the technical administrator configures KNOWLEDGE_AI_ENABLED, OPENAI_API_KEY and KNOWLEDGE_AI_MODEL in the backend environment and restarts the backend. Keep the key server-side; the feature is disabled by default and real provider use has not yet been verified for this installation.')

section('17. Common problems and practical checks')
bullets(['Cannot sign in: check the school address, username and password; use the reset workflow or contact an administrator. Reset emails require working email configuration.', 'Page or action is missing: confirm your assigned role and action permission. A list may be intentionally read-only.', 'No learners or assignments: confirm the current academic year, term, selected class, active enrolment and filters.', 'No report card: check that the correct exam has been released and the learner and marks are available.', 'No invoice or balance looks wrong: confirm year and term, fee structure, payment allocation, currency and receipt history; reconcile before making corrections.', 'A file does not open: confirm it is shared to your audience and that your account is authorised; ask the owner to check the upload and file type.', 'A notification or reset does not arrive: check the recipient address and configured delivery channel with an administrator.', 'Printing looks wrong: inspect browser preview, paper size, margins and scaling; try a normal desktop browser and verify a sample print.', 'A page fails to load: retry, check your connection and ask the technical administrator to check the app, database and service health.'])

section('18. Acceptance checklist and current limitations')
body('This document describes the current application, not a guarantee that every school workflow has been approved. Before live use, the school should complete role-based user acceptance testing against its own data and retain the results.')
bullets(['Check school profile, academic periods, enrolments, classes, users and role restrictions.', 'Compare learner records, attendance, fee structures, invoices, receipts and balances with approved source records.', 'Review marks, grade scales and report cards; verify the exam release process.', 'Test homework and shared files for each intended role, including uploads, downloads and failure cases.', 'Test representative documents and multi-page reports in a normal browser, as saved PDFs and on the intended printers.', 'Verify notifications, email reset, payroll, tax, finance, backup restoration and any enabled external integrations in the school environment.', 'Review mobile layouts and individually test remaining modules. Optional AI has only been tested with a mocked provider; it needs configuration and a live test.'])
body('For technical setup and the evolving test record, refer to the project README, docs/KNOWLEDGE_ASSISTANT.md, docs/TESTING_PROGRESS.md and docs/UAT.md. Ask the system administrator to maintain this guide when workflows or menus change.')

doc.multiBuild(story)
print(OUT)
