async function bookNow(bookingUid) {
  const method = document.querySelector('input[name="payment_method"]:checked')?.value; // "cc" or "momo"
  const useProfile = document.querySelector('input[name="use_profile_number"]:checked')?.value === "yes";
  const msisdn = useProfile
    ? document.querySelector('#profile_msisdn').dataset.number
    : document.querySelector('#other_msisdn').value;
  const email = document.querySelector('#payer_email').value;
  const cname = document.querySelector('#payer_name').value;
  const cnumber = document.querySelector('#payer_number').value; // your internal customer no
  const amount = parseInt(document.querySelector('#total_amount').dataset.amount, 10);
  const details = document.querySelector('#payment_details').value;

  const endpoint = bookingUid ? `/payment/start/${bookingUid}/` : `/payment/start/`;
  const res = await fetch(endpoint, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({ method, msisdn, email, cname, cnumber, amount, details })
  });
  const data = await res.json();
  if (!data.ok) {
    alert("Payment error: " + (data.error || "unknown"));
    return;
  }

  if (data.completed) {
    window.location.href = `/payment/success/?refid=${data.refid}`;
    return;
  }

  if (data.mode === "card" && data.redirect_url) {
    // CARD: redirect only here
    window.location.href = data.redirect_url;
    return;
  }

  if (data.mode === "momo") {
    // MOMO: Stay on page, show "Approve on your phone", then poll
    document.querySelector('#momo_wait').classList.remove('hidden');
    const refid = data.refid;

    const poll = setInterval(async () => {
      const sRes = await fetch(`/payment/kpay/status/${refid}/`);
      const sData = await sRes.json();
      if (!sData.ok) return; // ignore for now

      if (sData.state === "SUCCESS") {
        clearInterval(poll);
        window.location.href = `/payment/success/?refid=${refid}`;
      } else if (sData.state === "FAILED") {
        clearInterval(poll);
        window.location.href = `/payment/failed/?refid=${refid}`;
      }
    }, 3000);
  }
}
