// Describe recorded state without inferring a technical cause or a design failure.
export function customerIssue(task){
 const review=task.review||{};
 const failed=!!task.error||review.status==='failed';
 const needsChanges=review.verdict==='changes_requested'||review.status==='changes_requested';
 const title=failed?'Work stopped before this result was ready':needsChanges?'The team has changes to make':'Your result is not ready yet';
 const intro=review.customer_summary||(failed?'A team run stopped before it could finish. Your result has not been marked ready.':needsChanges?'The team’s review found changes that need attention before this result can be presented.':'The team has not finished checking this result. No new approval is being requested.');
 return {title,intro,points:[],next:'Theo owns the customer update. The team must establish the remaining problem and the next step before asking you for another decision.',question:'Is there anything about the outcome you would like Theo to know?'};
}
