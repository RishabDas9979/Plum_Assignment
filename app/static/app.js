const uploadBtn = document.getElementById('uploadBtn')
const fileInput = document.getElementById('file')
const uploadResult = document.getElementById('uploadResult')
const runTestsBtn = document.getElementById('runTests')
const testResults = document.getElementById('testResults')
const resultsTableBody = document.querySelector('#resultsTable tbody')

uploadBtn.onclick = async () => {
  if (!fileInput.files.length) return alert('Select a file')
  const f = fileInput.files[0]
  const fd = new FormData()
  fd.append('file', f)
  uploadResult.innerText = 'Uploading...'
  const resp = await fetch('/upload', { method: 'POST', body: fd })
  const data = await resp.json()
  uploadResult.innerText = JSON.stringify(data, null, 2)
  // poll for result
  const job = data.job_id
  pollResult(job)
}

async function pollResult(job) {
  uploadResult.innerText = 'Processing...'
  while (true) {
    const r = await fetch(`/result/${job}`)
    if (r.status === 202) {
      await new Promise(resolve => setTimeout(resolve, 1000))
      continue
    }
    const d = await r.json()
    uploadResult.innerText = JSON.stringify(d, null, 2)
    break
  }
}

runTestsBtn.onclick = async () => {
  testResults.innerText = 'Running tests...'
  const r = await fetch('/test_cases')
  const payload = await r.json()
  const cases = payload.test_cases || []
  resultsTableBody.innerHTML = ''
  for (const c of cases) {
    const res = await fetch('/adjudicate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(c.input_data) })
    const out = await res.json()
    const pass = (c.expected_output.decision === out.decision) && (c.expected_output.approved_amount == out.approved_amount || c.expected_output.approved_amount === undefined)
    const tr = document.createElement('tr')
    tr.innerHTML = `<td>${c.case_id}</td><td>${out.decision}</td><td>${out.approved_amount || 0}</td><td style="color:${pass? 'green':'red'}">${pass}</td><td><button data-case='${c.case_id}'>View</button></td>`
    resultsTableBody.appendChild(tr)
    tr.querySelector('button').onclick = () => {
      alert(JSON.stringify({ expected: c.expected_output, actual: out }, null, 2))
    }
  }
  testResults.innerText = 'Done'
}
