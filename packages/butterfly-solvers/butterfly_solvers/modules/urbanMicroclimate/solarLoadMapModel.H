/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
-------------------------------------------------------------------------------
License
    This file is part of Butterfly Solver.

    Butterfly Solver is free software: you can redistribute it and/or modify it
    under the terms of the GNU General Public License as published by the Free
    Software Foundation, either version 3 of the License, or (at your option)
    any later version.

Class
    Foam::solvers::solarLoadMapModel

Description
    Runtime solar-load map validation for Butterfly urban microclimate cases.

SourceFiles
    solarLoadMapModel.C

\*---------------------------------------------------------------------------*/

#ifndef solarLoadMapModel_H
#define solarLoadMapModel_H

#include "DynamicList.H"
#include "IOdictionary.H"
#include "Switch.H"
#include "fvMatrix.H"
#include "fvMesh.H"

namespace Foam
{
namespace solvers
{

class solarLoadMapModel
{
    // Private Data

        //- Mesh that owns the solar-load patches
        const fvMesh& mesh_;

        //- Owner cells receiving the solar heat source
        DynamicList<label> cells_;

        //- Solar power added to each owner cell [W]
        DynamicList<scalar> powers_;

        //- Boundary patch indices receiving solar flux
        DynamicList<label> patchIds_;

        //- Solar flux assigned to each boundary patch [W/m2]
        DynamicList<scalar> patchFluxes_;

        //- Total mapped shortwave flux values [W/m2]
        scalar totalFlux_;

        //- Total mapped solar power [W]
        scalar totalPower_;

        //- True when at least one solar-load mapping is active
        Switch active_;

        //- True after the energy-source log has been written
        mutable bool sourceLogged_;


    // Private Member Functions

        //- Read solarLoadProperties and validate patch mappings
        void read();

        //- Count load mappings and cache owner-cell source terms
        label countPatchMappings
        (
            const dictionary& loadsDict
        );


public:

    // Constructors

        //- Construct from mesh and constant/solarLoadProperties
        solarLoadMapModel(const fvMesh& mesh);

        //- Disallow default bitwise copy construction
        solarLoadMapModel(const solarLoadMapModel&) = delete;


    //- Destructor
    ~solarLoadMapModel();


    // Member Functions

        //- Add the mapped solar heat source to the energy equation
        void addSup(fvScalarMatrix& eqn) const;

        //- Return mapped shortwave flux for a boundary patch
        scalar patchFlux(const label patchi) const;


    // Member Operators

        //- Disallow default bitwise assignment
        void operator=(const solarLoadMapModel&) = delete;
};

} // End namespace solvers
} // End namespace Foam

#endif

// ************************************************************************* //
