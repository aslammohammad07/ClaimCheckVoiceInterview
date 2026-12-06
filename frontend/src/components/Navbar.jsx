import { Link, NavLink } from "react-router-dom";

export default function Navbar() {
  return (
    <header className="nav">
      <div className="container nav-inner">
        <Link to="/" className="brand">
          <span className="brand-mark">C</span>
          ClaimCheck
        </Link>
        <nav className="nav-links">
          <NavLink to="/" end>Home</NavLink>
          <NavLink to="/interview">Interview</NavLink>
          <NavLink to="/history">History</NavLink>
          <Link to="/interview" className="btn btn-small">Start</Link>
        </nav>
      </div>
    </header>
  );
}
