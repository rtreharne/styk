// Lets the creator choose the frame's width; the embed code is swapped to match. Without this script
// the choice is not offered and the code keeps the readable width.
const choice = document.querySelector("[data-embed-width]");
const code = document.getElementById("embed");
if (choice && code) {
  choice.hidden = false;
  choice.addEventListener("change", (event) => {
    code.value = code.dataset[event.target.value];
    const status = code.parentElement.querySelector("[data-copied]");
    if (status) status.textContent = "";
  });
}
